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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    // [EXITS] The exits of TradingView's broker emulator: strategy.exit(), strategy.close(), strategy.close_all(), the
    // order queue and the way a bar's price reaches it.
    //
    // Two books stand side by side. The trade rows (OpenTrades) are what the reports show; by default every closing order
    // takes them oldest first, whichever entry it names (user manual, Strategies, "Closing a market position":
    // close_entries_rule "FIFO"). The entry fills (EntryFill) are what the orders stand on: a strategy.exit() call places
    // one order (ExitLeg) per filled entry, priced from that entry's own fill and sized from its own quantity, and a
    // closing fill comes off the entry the order stood on.
    //
    // The behaviour below was measured on TradingView by PyneSys (PyneCore, lib/strategy and its tests t10_fills,
    // t30_exits, t31_trailing, t40_orders, 2026); tests/PineRuntime.GateTest/Fills.cs holds our own cases of each rule.
    public sealed partial class StrategyEngine
    {
        private const double Dust = 1e-12;

        /// <summary>What a triggered order is filled as.</summary>
        internal enum Cause { Stop, Trail, Limit }

        /// <summary>One filled entry and what of its quantity the closing orders have left.</summary>
        internal sealed class EntryFill
        {
            public string Id = "";
            public int Dir;
            public double Price;
            /// <summary>The quantity of the fill and what is left of it.</summary>
            public double Filled, Left;
            /// <summary>Opened by an exit order that ran past the position it closed.</summary>
            public bool FromExit;
            public bool Spent;
            /// <summary>The exit orders that stand on this fill.</summary>
            public readonly List<ExitLeg> Legs = new List<ExitLeg>();
        }

        /// <summary>The arguments of one strategy.exit() call.</summary>
        internal sealed class ExitCall
        {
            public string Id = "";
            public double Qty, QtyPercent, Profit, Limit, Loss, Stop, TrailPrice, TrailPoints, TrailOffset;
            public string? OcaName, Comment, CommentProfit, CommentLoss, CommentTrailing;

            /// <summary>No price argument is given: the call holds its share of the entry and never fills.</summary>
            public bool NoLevel => double.IsNaN(Profit) && double.IsNaN(Limit) && double.IsNaN(Loss) && double.IsNaN(Stop)
                && double.IsNaN(TrailPrice) && double.IsNaN(TrailPoints);

            public string? CommentOf(Cause cause) => cause switch
            {
                Cause.Limit => CommentProfit ?? Comment,
                Cause.Trail => CommentTrailing ?? Comment,
                _ => CommentLoss ?? Comment,
            };
        }

        /// <summary>One exit order: a call of strategy.exit() on one filled (or still pending) entry.</summary>
        internal sealed class ExitLeg
        {
            public ExitCall Call = null!;
            public string EntryId = "";
            /// <summary>The entry fill the order stands on; null while the entry order waits.</summary>
            public EntryFill? Fill;
            /// <summary>The side of the position it closes.</summary>
            public int Dir;
            public double Qty;
            /// <summary>The share of the entry it reserves against the other exits, and the entry quantity the share was
            /// taken of: a share of another quantity is stale and holds nothing.</summary>
            public double Slice, Basis;
            /// <summary>A call without a quantity: it takes whatever the other exits leave.</summary>
            public bool Rest;
            /// <summary>Its call named the entry (from_entry).</summary>
            public bool Named;
            /// <summary>Its call named no entry and the entry was not filled yet.</summary>
            public bool ForLater;
            /// <summary>The bar of the last call.</summary>
            public int Bar;
            /// <summary>Its place in the queue, the place it was given when it was placed, the number of its last call.</summary>
            public int Seq, PlaceSeq, IssueSeq;
            public double Limit = double.NaN, Stop = double.NaN, Activation = double.NaN;
            public double Offset;
            /// <summary>The trailing stop: started, the best price since, the stop, and with [CLOSED-TRAIL] the best price
            /// of the bar on the way.</summary>
            public bool Armed;
            public double Best, Trail = double.NaN, NextBest = double.NaN;
            /// <summary>It has filled; its share stays reserved until its entry is spent.</summary>
            public bool Fired;
            /// <summary>Its call gave no level.</summary>
            public bool Dormant;
            /// <summary>It fills with the quantity it had when the orders of the moment triggered.</summary>
            public bool Locked;
            /// <summary>Triggered at the open or the close while market orders stated before it still wait.</summary>
            public bool Outlasts;
            /// <summary>Its entry filled at the moment the price stands at.</summary>
            public bool Fresh;
            /// <summary>An entry of its id was closed since its last call: it covers no later entry of the id.</summary>
            public bool Exhausted;
            /// <summary>A reversal of the position was refused at its fill: the order does nothing until the script calls
            /// it again or a margin call changes the position.</summary>
            public bool Withdrawn;
            public bool Gone;
            public List<ExitLeg> Home = null!;

            public bool Trailing => !double.IsNaN(Activation);
            public bool Live => !Fired && !Dormant && !Gone && !Withdrawn && Fill is not null;
        }

        /// <summary>An order the price has reached.</summary>
        private struct Trigger
        {
            public PendingOrder? Order;
            public ExitLeg? Leg;
            public Cause Cause;
            /// <summary>Where on the path it triggers, and the price it fills at before slippage.</summary>
            public double Level, Price;
            /// <summary>How far the path runs until then.</summary>
            public double Distance;
            /// <summary>The leg of an entry that has just filled beyond the leg's level, and how far beyond.</summary>
            public bool Late;
            public double Beyond;

            public int Seq => Order?.Seq ?? Leg!.Seq;

            /// <summary>The order of the fills: along the path; at one level the orders resting there before the legs an
            /// entry just brought in, stops before limits, then the queue.</summary>
            public bool Before(in Trigger other)
            {
                if (Distance != other.Distance)
                    return Distance < other.Distance;
                if (Late != other.Late)
                    return !Late;
                if (Cause == Cause.Limit != (other.Cause == Cause.Limit))
                    return Cause != Cause.Limit;
                if (Late && Beyond != other.Beyond)
                    return Beyond < other.Beyond;
                return Seq < other.Seq;
            }
        }

        private readonly List<EntryFill> _fills = new List<EntryFill>();
        private readonly Dictionary<string, List<EntryFill>> _fillsOf = new Dictionary<string, List<EntryFill>>(StringComparer.Ordinal);
        /// <summary>The exit orders whose entry order has not filled yet.</summary>
        private readonly List<ExitLeg> _waiting = new List<ExitLeg>();
        /// <summary>The exit orders of the running moment whose entry an earlier order of it has closed.</summary>
        private readonly List<ExitLeg> _outliving = new List<ExitLeg>();
        /// <summary>The strategy.exit() calls without from_entry, one per id: each gives an exit to every entry that fills
        /// while the position lasts.</summary>
        private readonly List<ExitCall> _standing = new List<ExitCall>();

        /// <summary>True while the orders that trigger together fill one after another.</summary>
        private bool _instant;
        /// <summary>The side of the position the running moment closed; 0 when it closed none.</summary>
        private int _flatDir;
        private readonly HashSet<string> _spentIds = new HashSet<string>(StringComparer.Ordinal);
        /// <summary>The stops that trigger at the running moment: no OCA fill of the moment reduces them.</summary>
        private readonly HashSet<object> _instantStops = new HashSet<object>();
        private readonly List<ExitLeg> _touched = new List<ExitLeg>();
        /// <summary>The exits a close handed to the pending order of their entry id.</summary>
        private readonly List<ExitLeg> _carried = new List<ExitLeg>();
        /// <summary>The script's market closes that wait behind the market order being filled.</summary>
        private readonly List<PendingOrder> _waitingCloses = new List<PendingOrder>();
        /// <summary>The number of the market order being filled; the triggered stops stated after it keep out of its way.</summary>
        private int _shield;
        /// <summary>The order being filled.</summary>
        private PendingOrder? _running;
        /// <summary>The bar of the last strategy.close() that filled.</summary>
        private int _idCloseBar = -1;
        /// <summary>True while orders fill at the bar's close after the script.</summary>
        private bool _atClose;

        // --- the books ----------------------------------------------------------------------------------------------

        private static readonly List<EntryFill> s_noFills = new List<EntryFill>();

        private List<EntryFill> FillsOf(string id) => _fillsOf.TryGetValue(id, out var list) ? list : s_noFills;

        private IEnumerable<ExitLeg> StandingLegs()
        {
            foreach (var f in _fills)
                foreach (var leg in f.Legs)
                    yield return leg;
            foreach (var leg in _outliving)
                yield return leg;
        }

        private static void MoveTo(ExitLeg leg, List<ExitLeg> home)
        {
            leg.Home?.Remove(leg);
            leg.Home = home;
            home.Add(leg);
        }

        private static void Drop(ExitLeg leg)
        {
            leg.Gone = true;
            leg.Home.Remove(leg);
        }

        private void DropExits()
        {
            foreach (var leg in StandingLegs().Concat(_waiting).ToList())
                Drop(leg);
            _standing.Clear();
        }

        /// <summary>A quantity on TradingView's quantity grid, without the dirt of a subtraction.</summary>
        private double Grid(double qty)
        {
            if (Math.Abs(qty) <= Dust)
                return 0;
            double factor = LotFactor();
            return double.IsNaN(factor) ? qty : Units(qty, factor);
        }

        /// <summary>The pending strategy.entry or strategy.order of an id.</summary>
        private PendingOrder? PendingEntry(string id)
        {
            foreach (var o in _orders)
                if (o.Kind is OrderKind.Entry or OrderKind.Order && o.Id == id)
                    return o;
            return null;
        }

        /// <summary>The quantity a pending order carries now, without the reversal it froze.</summary>
        private double SizeNow(PendingOrder o)
        {
            double size = !double.IsNaN(o.BudgetMoney) ? MoneyQty(o.BudgetMoney, UnitCost(o.BudgetPrice)) - o.OcaReduced : o.Qty;
            return double.IsNaN(size) ? 0 : size;
        }

        /// <summary>What a pending order opens: nothing when the pyramiding limit will reject it, and only what is left
        /// beside the opposite position when it adds no reversal of its own.</summary>
        private double OpeningSize(PendingOrder o)
        {
            double size = SizeNow(o), position = PositionSize;
            bool market = double.IsNaN(o.Limit) && double.IsNaN(o.Stop);
            if (market && position * o.Direction > 0 && o.Kind == OrderKind.Entry && _fills.Count >= Settings.Pyramiding)
                return 0;
            if (market && o.SkipFlip && position * o.Direction < 0)
                size -= Math.Abs(position);
            return Math.Max(0, size);
        }

        // --- strategy.exit() ----------------------------------------------------------------------------------------

        /// <summary>
        /// strategy.exit(). With from_entry the call places one order on each open fill of that entry id, or one that waits
        /// for the id's pending order while none is open; with neither it does nothing. Without from_entry it places one
        /// on every open fill and on each pending order that opens the position or adds to it, and stands for every entry
        /// that fills later until the position is flat or turns over, or the exit id is cancelled.
        /// </summary>
        public void Exit(string id, string? fromEntry, double qty, double qtyPercent, double profit, double limit, double loss, double stop,
            double trailPrice, double trailPoints, double trailOffset, string? comment, string? commentProfit, string? commentLoss, string? commentTrailing,
            string? ocaName = null)
        {
            // A negative quantity makes the call do nothing (measured).
            if (qty < 0)
                return;
            var call = new ExitCall
            {
                Id = id, Qty = qty, QtyPercent = qtyPercent, Profit = profit, Limit = limit, Loss = loss, Stop = stop, TrailPrice = trailPrice,
                TrailPoints = trailPoints,
                // Whole ticks, none below zero; a trail without an offset has an offset of 0 (measured).
                TrailOffset = double.IsNaN(trailOffset) ? 0 : Math.Max(0, Math.Truncate(trailOffset)),
                OcaName = string.IsNullOrEmpty(ocaName) ? null : ocaName,
                Comment = comment, CommentProfit = commentProfit, CommentLoss = commentLoss, CommentTrailing = commentTrailing,
            };
            if (!string.IsNullOrEmpty(fromEntry))
            {
                var fills = FillsOf(fromEntry);
                if (fills.Count > 0)
                {
                    foreach (var f in fills.OrderBy(x => x.FromExit ? 0 : 1).ToList())
                        Issue(call, fromEntry, f, f.Dir, f.Filled, false);
                }
                else if (PendingEntry(fromEntry) is { } entry)
                    Issue(call, fromEntry, null, entry.Direction, OpeningSize(entry), false);
                foreach (var leg in LegsOf(fromEntry))
                    if (leg.Call.Id == id)
                        leg.Named = true;
                return;
            }
            var open = InTargetOrder();
            double position = PositionSize;
            var pending = _orders.Where(o => o.Kind is OrderKind.Entry or OrderKind.Order && (open.Count == 0 || position * o.Direction > 0))
                .Select(o => (Order: o, Size: OpeningSize(o))).ToList();
            foreach (var f in open)
                Issue(call, f.Id, f, f.Dir, f.Filled, false);
            foreach (var (order, size) in pending)
            {
                bool known = _waiting.Any(x => x.EntryId == order.Id && x.Call.Id == id);
                if (Issue(call, order.Id, null, order.Direction, size, false) is { } leg && !known)
                    leg.ForLater = true;
            }
            if (open.Count == 0 && pending.Count == 0)
                return;
            int at = _standing.FindIndex(x => x.Id == id);
            if (at < 0)
                _standing.Add(call);
            else
                _standing[at] = call;
        }

        private IEnumerable<ExitLeg> LegsOf(string entryId) =>
            FillsOf(entryId).SelectMany(f => f.Legs).Concat(_waiting.Where(x => x.EntryId == entryId));

        /// <summary>The open fills in the order a call without from_entry covers them: those an exit order opened first,
        /// then the entry ids in the order of TradingView's hash map (a Java HashMap of the ids), each id oldest first
        /// (measured).</summary>
        private List<EntryFill> InTargetOrder()
        {
            if (_fills.Count < 2)
                return _fills.ToList();
            var ids = new List<string>();
            foreach (var f in _fills)
                if (!ids.Contains(f.Id))
                    ids.Add(f.Id);
            int buckets = 16;
            while (ids.Count > 0.75 * buckets)
                buckets *= 2;
            static int Hash(string s)
            {
                int h = 0;
                foreach (char c in s)
                    h = unchecked(31 * h + c);
                return h ^ (int)((uint)h >> 16);
            }
            var rank = ids.OrderBy(x => Hash(x) & (buckets - 1)).Select((x, i) => (x, i)).ToDictionary(x => x.x, x => x.i, StringComparer.Ordinal);
            return _fills.OrderBy(f => f.FromExit ? 0 : 1).ThenBy(f => rank[f.Id]).ToList();
        }

        /// <summary>
        /// Places or modifies the order of one call on one entry. The exits of an entry reserve shares of its quantity,
        /// first come, first served, a filled one keeping its share: qty takes at most what the others left, qty_percent
        /// that part of the entry's whole quantity (floored to the lot, one lot at least), a call with neither the rest.
        /// An order that has filled is not placed again for the same entry. A call that repeats the resting order's
        /// prices and quantity leaves it in its place in the queue; any other moves it behind all resting orders.
        /// </summary>
        private ExitLeg? Issue(ExitCall call, string entryId, EntryFill? fill, int dir, double size, bool atFill)
        {
            var list = fill is null ? _waiting : fill.Legs;
            var old = list.Find(x => x.Call.Id == call.Id && x.EntryId == entryId);
            if (old is { Fired: true })
                return old;
            double reserved = 0;
            foreach (var x in list)
                if (x != old && x.EntryId == entryId && x.Basis == size)
                    reserved += x.Slice;
            double free = Math.Max(0, Grid(size - reserved)), slice = free;
            bool rest = double.IsNaN(call.Qty) && double.IsNaN(call.QtyPercent);
            if (!double.IsNaN(call.Qty))
            {
                if (ExplicitQty(call.Qty) <= 0)
                    rest = true;
                else if (call.Qty < free)
                    slice = ExplicitQty(call.Qty);
            }
            else if (!double.IsNaN(call.QtyPercent))
            {
                double share = Math.Min(size * call.QtyPercent / 100, free);
                slice = LotFloor(share);
                double lot = 1 / LotFactor();
                if (slice == 0 && share > 0 && LotFloor(free) > 0 && !double.IsNaN(lot))
                    slice = lot;
            }
            double qty = fill is null ? slice : Math.Min(slice, fill.Left);
            if (qty <= Dust && !(rest && fill is null))
            {
                if (call.NoLevel && old is not null)
                    Drop(old);
                return old is { Gone: false } ? old : null;
            }
            var leg = new ExitLeg
            {
                Call = call, EntryId = entryId, Fill = fill, Dir = dir, Qty = qty, Slice = slice, Basis = size, Rest = rest, Dormant = call.NoLevel,
                Bar = _c.Bar, Offset = call.TrailOffset, Named = old is { Named: true }, ForLater = old is { ForLater: true },
            };
            leg.Seq = leg.PlaceSeq = leg.IssueSeq = ++_seq;
            Price(leg);
            if (old is not null)
            {
                if (SamePlace(old, leg))
                {
                    leg.Seq = old.Seq;
                    leg.PlaceSeq = old.PlaceSeq;
                }
                // The trail goes on when its activation is stated as before; another offset alone moves the stop on the
                // same best price (measured).
                bool sameTrail = old.Trailing && leg.Trailing && (!double.IsNaN(call.TrailPoints) ? old.Call.TrailPoints.Equals(call.TrailPoints)
                    : double.IsNaN(old.Call.TrailPoints) && old.Call.TrailPrice.Equals(call.TrailPrice));
                if (sameTrail)
                {
                    leg.Armed = old.Armed;
                    leg.Best = old.Best;
                    leg.NextBest = old.NextBest;
                    leg.Trail = leg.Armed ? TrailStop(leg) : double.NaN;
                }
                else if (!atFill)
                    SeedTrail(leg);
                Drop(old);
            }
            else if (!atFill)
                SeedTrail(leg);
            MoveTo(leg, list);
            return leg;
        }

        private static bool SamePlace(ExitLeg x, ExitLeg y) =>
            x.Qty == y.Qty && x.Dir == y.Dir && x.Dormant == y.Dormant && x.Offset == y.Offset && x.Call.Profit.Equals(y.Call.Profit)
            && x.Call.Loss.Equals(y.Call.Loss) && x.Call.TrailPoints.Equals(y.Call.TrailPoints) && x.Limit.Equals(y.Limit) && x.Stop.Equals(y.Stop)
            && x.Activation.Equals(y.Activation);

        /// <summary>
        /// The order's prices on the tick grid: the target and the activation of the trail away from the entry's side, the
        /// stop toward it; distances in ticks count from the entry's own fill. Where a price and a distance are both given
        /// the nearer one counts in Pine 6, the price alone before it (user manual, migration to v6).
        /// </summary>
        private void Price(ExitLeg leg)
        {
            var call = leg.Call;
            int d = leg.Dir;
            leg.Limit = PriceRound(call.Limit, d);
            leg.Stop = PriceRound(call.Stop, -d);
            leg.Activation = PriceRound(call.TrailPrice, d);
            if (leg.Fill is not { } fill)
                return;
            double tick = _c.Symbol.MinTick;
            double Nearer(double price, double ticks, int away, bool high)
            {
                if (double.IsNaN(ticks) || !double.IsNaN(price) && _c.Version < 6)
                    return price;
                double level = PriceRound(fill.Price + away * tick * ticks, away);
                return double.IsNaN(price) || (high ? level > price : level < price) ? level : price;
            }
            leg.Limit = Nearer(leg.Limit, call.Profit, d, d < 0);
            leg.Stop = Nearer(leg.Stop, call.Loss, -d, d > 0);
            leg.Activation = Nearer(leg.Activation, call.TrailPoints, d, d < 0);
        }

        /// <summary>
        /// An exit called while its entry is open starts its trail from the close of that bar: it runs only when the close
        /// has reached the activation price, with the close, not the bar's extreme, as the best price (measured).
        /// </summary>
        private void SeedTrail(ExitLeg leg)
        {
            if (leg.Fill is not null && leg.Trailing)
                Follow(leg, _close);
        }

        /// <summary>Starts the trail or takes over a better price; true when the stop moves.</summary>
        private bool Follow(ExitLeg leg, double price)
        {
            int d = leg.Dir;
            if (!leg.Armed)
            {
                if (d > 0 ? !(price >= leg.Activation) : !(price <= leg.Activation))
                    return false;
                leg.Armed = true;
            }
            else if (d > 0 ? !(price > leg.Best) : !(price < leg.Best))
                return false;
            leg.Best = price;
            leg.Trail = TrailStop(leg);
            return true;
        }

        private double TrailStop(ExitLeg leg)
        {
            double tick = _c.Symbol.MinTick;
            return Math.Floor((leg.Best - leg.Dir * leg.Offset * tick) / tick + 0.5) * _c.syminfo_minmove / _c.syminfo_pricescale;
        }

        /// <summary>A price of the path reaches the trail: at once, or with [CLOSED-TRAIL] at the end of the bar.</summary>
        private bool Tick(ExitLeg leg, double price)
        {
            if (!Settings.TrailOnClosedBars || leg.Offset == 0)
                return Follow(leg, price);
            if (double.IsNaN(leg.NextBest) || (leg.Dir > 0 ? price > leg.NextBest : price < leg.NextBest))
                leg.NextBest = price;
            return false;
        }

        /// <summary>The price has come to a point of the path: the trails that move queue behind the resting orders, in
        /// the order they were placed.</summary>
        private void TickTrails(double price, bool endOfBar = false)
        {
            List<ExitLeg>? moved = null;
            foreach (var leg in StandingLegs())
            {
                if (!leg.Trailing || !leg.Live)
                    continue;
                bool moves;
                if (endOfBar)
                {
                    moves = !double.IsNaN(leg.NextBest) && Follow(leg, leg.NextBest);
                    leg.NextBest = double.NaN;
                }
                else
                    moves = Tick(leg, price);
                if (moves)
                    (moved ??= new List<ExitLeg>()).Add(leg);
            }
            if (moved is not null)
                foreach (var leg in moved.OrderBy(x => x.PlaceSeq))
                    leg.Seq = ++_seq;
        }

        /// <summary>[CLOSED-TRAIL] A bar of the walk has ended: the trailing stops take over what it reached.</summary>
        private void SettleTrails()
        {
            if (Settings.TrailOnClosedBars)
                TickTrails(double.NaN, endOfBar: true);
        }

        // --- strategy.close(), strategy.close_all(), strategy.cancel() ------------------------------------------------

        /// <summary>
        /// strategy.close() and strategy.close_all(). A close is sized when it is called, from what the entry id has open
        /// then; without an open entry of the id it does nothing. In Pine 6 the closes of different statements stand side
        /// by side and a statement called again replaces its own; before, one close per id stands and a further one is
        /// sized from what it leaves open (measured). <paramref name="site"/> names the calling statement.
        /// </summary>
        public void Close(string id, string? comment, double qty, double qtyPercent, bool immediately, bool closeAll = false, object? site = null)
        {
            double position = PositionSize;
            if (position == 0)
                return;
            var o = new PendingOrder { Kind = closeAll ? OrderKind.CloseAll : OrderKind.Close, Id = id, Direction = -Math.Sign(position), Comment = comment,
                Site = site, Bar = _c.Bar, FillsBefore = _fillCount };
            bool oneSlot = _c.Version < 6;
            if (closeAll)
                o.Qty = Math.Abs(position);
            else
            {
                var fills = FillsOf(id);
                if (fills.Count == 0)
                    return;
                double open = Grid(fills.Sum(f => f.Left));
                if (oneSlot && _orders.Concat(_immediateCloses).FirstOrDefault(x => x.Kind == OrderKind.Close && x.Id == id) is { } standing)
                {
                    open = Grid(open - standing.Qty);
                    if (open <= 0)
                        return;
                }
                double explicitQty = double.IsNaN(qty) ? 0 : ExplicitQty(Math.Abs(qty));
                if (explicitQty > 0)
                    o.Qty = Math.Min(explicitQty, open);
                else if (double.IsNaN(qty) && !double.IsNaN(qtyPercent))
                {
                    double whole = Settings.CloseEntriesRule == "ANY" ? fills.Sum(f => f.Filled) : open;
                    double share = Math.Min(whole * qtyPercent / 100, open), lot = 1 / LotFactor();
                    o.Qty = LotFloor(share);
                    if (o.Qty == 0 && share > 0 && LotFloor(open) > 0 && !double.IsNaN(lot))
                        o.Qty = lot;
                    if (o.Qty <= 0)
                        return;
                }
                else
                    o.Qty = open;
                o.SizedFrom = fills.ToArray();
            }
            o.Seq = o.IssueSeq = ++_seq;
            var list = immediately ? _immediateCloses : _orders;
            bool Replaced(PendingOrder x) => x.Kind == o.Kind && x.Id == o.Id && (oneSlot || x.Site == site);
            int at = list.FindIndex(Replaced);
            (immediately ? _orders : _immediateCloses).RemoveAll(Replaced);
            if (at < 0)
                list.Add(o);
            else
            {
                if (list[at].Bar == o.Bar)
                    o.Seq = list[at].Seq;
                list[at] = o;
            }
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
                    Execute(o, Slip(_close, o.Direction));
        }

        /// <summary>
        /// Fills a close. One whose entries an earlier market order of the same moment closed lives on and closes at most
        /// its quantity of whatever is open on the side it was placed against; one sized from several entries only when at
        /// least as many are open. strategy.close_all() closes the quantity it saw also when the position has become
        /// smaller, unless a strategy.close() of the bar made it so: the rest opens the other way (measured).
        /// </summary>
        private void FillClose(PendingOrder o, double price)
        {
            if (o.SizedFrom is { Length: > 1 } sized && sized.All(f => f.Spent))
            {
                if (_fills.Count < sized.Length)
                    return;
                o.Outlived = true;
            }
            double position = PositionSize;
            if (position * o.Direction >= 0)
                return;
            bool all = o.Kind == OrderKind.CloseAll, any = !all && !o.Outlived && Settings.CloseEntriesRule == "ANY";
            double open = Math.Abs(position), qty = Math.Min(o.Qty, open), over = 0;
            if (all && !o.Outlived && _idCloseBar != _c.Bar && o.Qty - open > Dust)
                over = Grid(o.Qty - open);
            string exitId = all ? "Close position order" : o.Id;
            if (!all)
                _idCloseBar = _c.Bar;
            _pool = new CommissionPool { OrderQty = over > 0 ? (Cash.Exact(open) + Cash.Exact(over)).ToDouble() : 0 };
            _turning = o.Outlived ? o : null;
            qty = CloseRows(any ? OpenTrades.Where(t => t.EntryId == o.Id).ToList() : OpenTrades.ToList(), qty, price, exitId, o.Comment);
            _turning = null;
            Settle(qty, all || o.Outlived ? null : o.Id, null, !all && !o.Outlived);
            if (over > 0)
                Open(exitId, o.Direction * over, price, o.Comment);
            _pool = null;
        }

        /// <summary>
        /// strategy.cancel(): the entry or order with that id and the exits with that exit id; an exit of a cancelled entry
        /// stays. Cancelling an order of an oca.cancel group cancels the group (measured).
        /// </summary>
        public void Cancel(string id)
        {
            foreach (var leg in StandingLegs().Concat(_waiting).Where(x => x.Call.Id == id).ToList())
                Drop(leg);
            _standing.RemoveAll(x => x.Id == id);
            foreach (var o in _orders.Where(o => o.Id == id && o.Kind is OrderKind.Entry or OrderKind.Order).ToList())
            {
                _orders.Remove(o);
                if (o.OcaType == "cancel" && !string.IsNullOrEmpty(o.OcaName))
                    _orders.RemoveAll(x => x.OcaName == o.OcaName && x.OcaType == "cancel");
            }
        }

        /// <summary>strategy.cancel_all(): every order, of any type (user manual, Strategies, "Canceling orders").</summary>
        public void CancelAll()
        {
            _orders.Clear();
            _immediateCloses.Clear();
            DropExits();
        }

        // --- what a fill does to the books ----------------------------------------------------------------------------

        /// <summary>An entry has filled: the exits that waited for it stand on it now, and the calls that cover it place
        /// theirs.</summary>
        private EntryFill Bind(string id, double signedQty, double price, bool fromExit)
        {
            var fill = new EntryFill { Id = id, Dir = Math.Sign(signedQty), Price = price, Filled = Grid(Math.Abs(signedQty)), FromExit = fromExit };
            fill.Left = fill.Filled;
            _fills.Add(fill);
            if (!_fillsOf.TryGetValue(id, out var list))
                _fillsOf[id] = list = new List<EntryFill>();
            list.Add(fill);
            // The calls without from_entry end when the position turns over; one closed and opened again on the same side at
            // the same moment they still cover (measured).
            if (_flatDir != 0 && _flatDir != fill.Dir)
                EndStanding();
            _flatDir = 0;
            if (_waiting.Count == 0 && _standing.Count == 0 && list.Count == 1)
                return fill;
            foreach (var leg in _waiting.Where(x => x.EntryId == id).ToList())
            {
                MoveTo(leg, fill.Legs);
                leg.Fill = fill;
                leg.Dir = fill.Dir;
                leg.Seq = leg.PlaceSeq = ++_seq;
                if (leg.Rest)
                {
                    leg.Qty = leg.Slice = Math.Max(0, Grid(leg.Slice + fill.Filled - leg.Basis));
                    leg.Basis = fill.Filled;
                    if (leg.Qty <= 0)
                    {
                        Drop(leg);
                        continue;
                    }
                }
                Price(leg);
                Start(leg, price);
            }
            // A call covers its entry id, not one fill: an entry that adds to the position gets its own order from every
            // call on the id that stands on another open fill of it, else from the calls without from_entry.
            var calls = new List<ExitCall>();
            bool named = false;
            foreach (var leg in LegsOf(id))
            {
                if (!leg.Named)
                    continue;
                named = true;
                if (leg.Fill is { } other && other != fill && !leg.Exhausted && other.Dir == fill.Dir && calls.TrueForAll(x => x.Id != leg.Call.Id))
                    calls.Add(leg.Call);
            }
            if (!named)
                calls.AddRange(_standing);
            foreach (var call in calls)
            {
                if (fill.Legs.Exists(x => x.Call.Id == call.Id))
                    continue;
                if (Issue(call, id, fill, fill.Dir, fill.Filled, true) is not { } leg)
                    continue;
                leg.Named = named;
                leg.ForLater = !named;
                Start(leg, price);
            }
            return fill;
        }

        /// <summary>An exit whose entry has just filled at the price: the trail starts there.</summary>
        private void Start(ExitLeg leg, double price)
        {
            leg.Fresh = true;
            _touched.Add(leg);
            if (leg.Trailing && !_atClose)
                Tick(leg, price);
        }

        /// <summary>
        /// Takes a closing fill that stands on no single entry off the entry fills, oldest first (only those of
        /// <paramref name="id"/> when given), and cuts their exits to what is left. The exits of the entries such a close
        /// did not reach lose their footing until the script calls them again (<paramref name="cutTheRest"/>: a
        /// strategy.close() of part of an id, a margin call; measured).
        /// </summary>
        private void Settle(double qty, string? id, string? reversing, bool cutTheRest)
        {
            int side = _fills.Count == 0 ? 0 : _fills[0].Dir;
            var before = cutTheRest ? (id is null ? _fills : FillsOf(id)).Select(f => (Fill: f, f.Left)).ToList() : null;
            foreach (var f in (id is null ? _fills : FillsOf(id)).ToList())
            {
                if (qty <= Dust)
                    break;
                double part = Math.Min(f.Left, qty);
                qty -= part;
                f.Left = Grid(f.Left - part);
                if (f.Left <= 0)
                    Spend(f, true, reversing);
                else
                    CutLegs(f);
            }
            if (before is not null)
                foreach (var (f, left) in before)
                    if (!f.Spent && f.Left == left)
                        foreach (var leg in f.Legs.Where(x => !x.Fired && !x.Locked && !Shielded(x)).ToList())
                            Drop(leg);
            if (OpenTrades.Count == 0)
                Flattened(side);
        }

        private bool Shielded(ExitLeg leg) => _shield != 0 && leg.Outlasts && leg.IssueSeq > _shield;

        private void CutLegs(EntryFill f)
        {
            foreach (var leg in f.Legs)
            {
                if (leg.Fired || leg.Locked || leg.Qty <= f.Left + Dust)
                    continue;
                if (Shielded(leg))
                {
                    if (leg.Seq < _shield)
                        leg.Seq = ++_seq;
                    continue;
                }
                leg.Qty = f.Left;
                if (leg.Rest)
                    leg.Slice = f.Left;
                leg.Seq = ++_seq;
            }
        }

        /// <summary>
        /// An entry's quantity is spent: its exits go. A close that is no exit of the entry leaves them to a pending long
        /// order of the same id, which takes them over when it fills at the same open; a pending short order gets none
        /// (measured both ways).
        /// </summary>
        private void Spend(EntryFill f, bool carry, string? reversing)
        {
            f.Spent = true;
            _fills.Remove(f);
            var same = FillsOf(f.Id);
            same.Remove(f);
            bool last = same.Count == 0;
            if (last)
            {
                _fillsOf.Remove(f.Id);
                foreach (var o in _waitingCloses)
                    if (o.Kind == OrderKind.Close && o.Id == f.Id)
                        o.Outlived = true;
            }
            _spentIds.Add(f.Id);
            var pending = carry && last && f.Id != reversing ? PendingEntry(f.Id) : null;
            bool keep = pending is { Direction: > 0 };
            foreach (var leg in f.Legs.ToList())
            {
                if (leg.Locked || Shielded(leg))
                {
                    if (!leg.Locked && leg.Seq < _shield)
                        leg.Seq = ++_seq;
                    MoveTo(leg, _outliving);
                }
                else if (keep && !leg.Fired && leg.Dir > 0)
                {
                    if (_waiting.Find(x => x.EntryId == leg.EntryId && x.Call.Id == leg.Call.Id) is { } rival)
                        Drop(rival);
                    MoveTo(leg, _waiting);
                    leg.Fill = null;
                    leg.Outlasts = false;
                    _carried.Add(leg);
                }
                else
                    Drop(leg);
            }
            if (last)
                foreach (var leg in _waiting.Where(x => x.EntryId == f.Id && !_carried.Contains(x)).ToList())
                {
                    if (keep)
                        _carried.Add(leg);
                    else
                        Drop(leg);
                }
            if (!_instant)
                EndInstant();
        }

        /// <summary>The position is closed: nothing stands on it any more; the exits of pending entries stay.</summary>
        private void Flattened(int side)
        {
            _flatDir = side;
            _liveCalls.Clear();
            foreach (var f in _fills.ToList())
            {
                f.Spent = true;
                foreach (var leg in f.Legs.ToList())
                {
                    if (leg.Locked || Shielded(leg))
                        MoveTo(leg, _outliving);
                    else
                        Drop(leg);
                }
            }
            _fills.Clear();
            _fillsOf.Clear();
            foreach (var leg in _waiting.Where(x => _running?.Id != x.EntryId && PendingEntry(x.EntryId) is null).ToList())
                Drop(leg);
            foreach (var o in _waitingCloses)
                o.Outlived = true;
            if (!_instant)
                EndInstant();
        }

        private void EndStanding()
        {
            _standing.Clear();
            foreach (var leg in _waiting.Where(x => x.ForLater && !x.Named).ToList())
                Drop(leg);
        }

        /// <summary>The orders that triggered together are done, or a fill outside such a moment is.</summary>
        private void EndInstant()
        {
            _instant = false;
            if (_spentIds.Count > 0)
            {
                foreach (var leg in StandingLegs().Concat(_waiting))
                    if (leg.Named && _spentIds.Contains(leg.EntryId))
                        leg.Exhausted = true;
                _spentIds.Clear();
            }
            if (_flatDir != 0 && OpenTrades.Count == 0)
                EndStanding();
            _flatDir = 0;
            foreach (var leg in _touched)
                leg.Locked = leg.Fresh = leg.Outlasts = false;
            _touched.Clear();
            _instantStops.Clear();
            foreach (var leg in _outliving.ToList())
                Drop(leg);
        }

        // --- the fill of an exit --------------------------------------------------------------------------------------

        /// <summary>
        /// Fills an exit order. By default it takes the oldest trades, whichever entry it stands on, and its quantity comes
        /// off its own entry. One locked into the orders of a moment runs its whole quantity: what the position does not
        /// hold any more opens the other way under the exit's id, in the same order (measured).
        /// </summary>
        private void FillLeg(ExitLeg leg, double price, Cause cause)
        {
            double raw = cause == Cause.Limit ? price : Slip(price, -leg.Dir);
            price = TickSnap(raw);
            double held = Math.Max(0, PositionSize * leg.Dir), qty = leg.Qty, over = 0;
            bool any = Settings.CloseEntriesRule == "ANY";
            if (leg.Locked && !any)
                over = Grid(Math.Max(0, qty - held));
            leg.Fired = true;
            leg.Seq = 0;
            qty = Math.Min(qty, held);
            string? comment = leg.Call.CommentOf(cause);
            long legs = _legs;
            _pool = new CommissionPool { OrderQty = over > 0 && qty > Dust ? (Cash.Exact(qty) + Cash.Exact(over)).ToDouble() : 0 };
            if (leg.Call.OcaName is { } group)
                ReduceGroup(group, qty + over, leg);
            if (qty > Dust)
            {
                qty = CloseRows(any ? OpenTrades.Where(t => t.EntryId == leg.EntryId).ToList() : OpenTrades.ToList(), qty, price, leg.Call.Id, comment);
                if (leg.Fill is { Spent: false } own)
                {
                    own.Left = Grid(own.Left - Math.Min(own.Left, qty));
                    if (own.Left <= 0)
                        Spend(own, false, null);
                }
                if (OpenTrades.Count == 0)
                    Flattened(leg.Dir);
            }
            if (leg.Fill is not { Spent: false } && !leg.Gone)
                Drop(leg);
            if (over > 0)
                Open(leg.Call.Id, -leg.Dir * over, price, comment, fromExit: true);
            _pool = null;
            if (_legs != legs)
                Filled(raw, null);
        }

        /// <summary>
        /// Takes a fill off the other orders of its oca.reduce group, exits included; an order without quantity left goes,
        /// one that keeps some queues behind the resting orders. The stops that trigger at the moment of the fill keep
        /// theirs (measured).
        /// </summary>
        private void ReduceGroup(string group, double qty, object filled)
        {
            foreach (var x in _orders.Where(x => x != filled && x.OcaName == group && x.OcaType == "reduce" && !_instantStops.Contains(x)).ToList())
            {
                double left = SizeNow(x) + x.FlipExtra - qty;
                if (left <= Dust)
                {
                    _orders.Remove(x);
                    continue;
                }
                if (!double.IsNaN(x.BudgetMoney))
                    x.OcaReduced += qty;
                else
                {
                    x.Qty = Math.Max(0, Grid(x.Qty - qty));
                    x.FlipExtra = Math.Min(x.FlipExtra, left);
                }
                x.Seq = ++_seq;
            }
            foreach (var leg in StandingLegs().Concat(_waiting).Where(x => x != filled && x.Call.OcaName == group && !x.Fired && !_instantStops.Contains(x)).ToList())
            {
                leg.Qty = Grid(leg.Qty - qty);
                if (leg.Qty <= 0)
                    Drop(leg);
                else
                    leg.Seq = ++_seq;
            }
        }

        // --- the orders a price reaches -------------------------------------------------------------------------------

        private enum Batch { Open, SubBar, Close }

        /// <summary>
        /// The orders that fill where the price stands: at a bar's open the market orders in the order the script stated
        /// them, then every stop, limit and trailing order whose level the open has reached or passed, stops before
        /// limits, each kind from the level nearest the open; at the close (process_orders_on_close) the same for the
        /// orders of this bar. A market order does not touch the triggered stops stated after it. All of them fill at the
        /// open (the close), stops and market orders slipped. Then the exits of the entries that filled here fill if the
        /// price is already beyond their levels.
        /// </summary>
        private void FillBatch(double price, Batch kind, bool trailsGap = true)
        {
            bool open = kind == Batch.Open, close = kind == Batch.Close;
            if (kind != Batch.SubBar)
                RollDay();
            if (open)
                foreach (var leg in _waiting.Where(x => PendingEntry(x.EntryId) is null).ToList())
                    Drop(leg);
            if (close)
                BarCloseMarginCheck();
            _atClose = close;
            _carried.Clear();
            var gaps = Triggered(price, kind, trailsGap);
            _instant = true;
            foreach (var g in gaps)
                if (g.Cause != Cause.Limit)
                    _instantStops.Add((object?)g.Order ?? g.Leg!);
            try
            {
                if (kind != Batch.SubBar)
                {
                    StartBatch(price);
                    _marginBatch = true;
                    var market = _orders.Where(x => double.IsNaN(x.Limit) && double.IsNaN(x.Stop)).OrderBy(x => x.Seq).ToList();
                    _waitingCloses.AddRange(market.Where(x => x.Kind is OrderKind.Close or OrderKind.CloseAll));
                    foreach (var o in market)
                    {
                        _waitingCloses.Remove(o);
                        if (!_orders.Remove(o))
                            continue;
                        _shield = o.IssueSeq;
                        foreach (var g in gaps)
                            if (g.Leg is { } leg && g.Cause != Cause.Limit && leg.IssueSeq > o.IssueSeq && !leg.Outlasts)
                            {
                                leg.Outlasts = true;
                                _touched.Add(leg);
                            }
                        int fills = _fillCount;
                        Execute(o, Slip(price, o.Direction));
                        _shield = 0;
                        if (o.Kind is OrderKind.Close or OrderKind.CloseAll)
                            _batchCloseFilled = true;
                        else if (o.Kind == OrderKind.Entry && _fillCount != fills)
                            _openedSide = o.Direction;
                    }
                    _marginBatch = close;
                    if (close)
                        StartBatch(price);
                }
                foreach (var g in gaps)
                    if (g.Leg is { Gone: false, Fresh: false, Fired: false, Withdrawn: false } leg && g.Cause != Cause.Limit && leg.Fill is not null)
                        Lock(leg);
                while (gaps.Count > 0)
                {
                    int next = 0;
                    for (int k = 1; k < gaps.Count; k++)
                        if (GapBefore(gaps[k], gaps[next], price))
                            next = k;
                    var g = gaps[next];
                    gaps.RemoveAt(next);
                    if (g.Order is { } order ? !_orders.Contains(order) : !g.Leg!.Live || g.Leg.Fresh)
                        continue;
                    _instantStops.Remove((object?)g.Order ?? g.Leg!);
                    FillTrigger(g, open);
                }
                var fresh = _touched.Where(x => x.Fresh && x.Live).ToList();
                EndInstant();
                foreach (var leg in _carried)
                    if (leg is { Gone: false, Fill: null })
                        Drop(leg);
                _carried.Clear();
                FillFresh(fresh, price);
            }
            finally
            {
                _marginBatch = false;
                _atClose = false;
                _shield = 0;
                _waitingCloses.Clear();
            }
        }

        private void StartBatch(double price)
        {
            _barStartSize = PositionSize;
            _barStartEquity = EquityAt(price);
            _batchCloseFilled = false;
            _openedSide = 0;
        }

        /// <summary>Keeps the quantity of a triggered stop for the running moment: what its entry has left, or, for one
        /// stated after a market order that filled first, what is left of the position.</summary>
        private void Lock(ExitLeg leg)
        {
            double cap = leg.Outlasts ? Math.Max(0, PositionSize * leg.Dir) : leg.Fill!.Left;
            leg.Qty = Math.Min(leg.Qty, cap);
            if (leg.Qty <= Dust)
            {
                Drop(leg);
                return;
            }
            leg.Locked = true;
            _touched.Add(leg);
        }

        /// <summary>The orders whose level the price has reached or passed.</summary>
        private List<Trigger> Triggered(double price, Batch kind, bool trailsGap)
        {
            var hits = new List<Trigger>();
            foreach (var o in _orders)
            {
                bool hasLimit = !double.IsNaN(o.Limit), hasStop = !double.IsNaN(o.Stop) && !o.StopTriggered;
                if (!hasLimit && !hasStop || kind == Batch.Close && o.Bar != _c.Bar)
                    continue;
                if (hasStop)
                {
                    if (o.Direction > 0 ? price < o.Stop : price > o.Stop)
                        continue;
                    if (!hasLimit)
                        hits.Add(new Trigger { Order = o, Cause = Cause.Stop, Level = o.Stop, Price = price });
                    else if (LimitMet(price, o.Limit, o.Direction))
                        hits.Add(new Trigger { Order = o, Cause = Cause.Limit, Level = o.Limit, Price = price });
                    else
                        o.StopTriggered = true;
                }
                else if (LimitMet(price, o.Limit, o.Direction))
                    hits.Add(new Trigger { Order = o, Cause = Cause.Limit, Level = o.Limit, Price = price });
            }
            foreach (var leg in StandingLegs())
            {
                if (!leg.Live || kind == Batch.Close && leg.Bar != _c.Bar)
                    continue;
                int d = leg.Dir;
                bool stop = d > 0 ? price <= leg.Stop : price >= leg.Stop;
                bool trail = trailsGap && leg.Armed && (d > 0 ? price <= leg.Trail : price >= leg.Trail);
                if (trail && (!stop || (d > 0 ? leg.Trail >= leg.Stop : leg.Trail <= leg.Stop)) && (stop || !LimitMet(price, leg.Limit, -d)))
                    hits.Add(new Trigger { Leg = leg, Cause = Cause.Trail, Level = leg.Trail, Price = price });
                else if (stop)
                    hits.Add(new Trigger { Leg = leg, Cause = Cause.Stop, Level = leg.Stop, Price = price });
                else if (LimitMet(price, leg.Limit, -d))
                    hits.Add(new Trigger { Leg = leg, Cause = Cause.Limit, Level = leg.Limit, Price = price });
            }
            return hits;
        }

        /// <summary>The order of the fills at an open: stops before limits, the level nearest the price first, of two at the
        /// same distance the lower, then the queue. A sell stop order exactly at the open fills after a buy stop order there,
        /// whichever the script placed first (TradingView's list of the pineforge probe order-dual-stop-open-tie-01: 392
        /// of 392 bars opening on both stops filled the buy first).</summary>
        private static bool GapBefore(in Trigger x, in Trigger y, double price)
        {
            if (x.Cause == Cause.Limit != (y.Cause == Cause.Limit))
                return x.Cause != Cause.Limit;
            double dx = Math.Abs(price - x.Level), dy = Math.Abs(price - y.Level);
            if (dx != dy)
                return dx < dy;
            if (x.Level != y.Level)
                return x.Level < y.Level;
            if (dx == 0 && x.Cause == Cause.Stop && x.Order is { } a && y.Order is { } b && a.Direction != b.Direction)
                return a.Direction > 0;
            return x.Seq < y.Seq;
        }

        /// <summary>Whether a limit is filled at a price standing there. strategy(backtest_fill_limits_assumption=N): only
        /// when the price is N ticks past the level (measured).</summary>
        private bool LimitMet(double price, double limit, int direction) =>
            !double.IsNaN(limit) && (direction > 0 ? price <= LimitReach(limit, direction) : price >= LimitReach(limit, direction));

        /// <summary>The price the path must reach to fill a limit order of a direction.</summary>
        private double LimitReach(double limit, int direction)
        {
            if (!(Settings.BacktestFillLimitsAssumption > 0))
                return limit;
            double price = limit - direction * Settings.BacktestFillLimitsAssumption * _c.Symbol.MinTick;
            double ticks = price * _c.syminfo_pricescale / _c.syminfo_minmove, whole = Math.Round(ticks);
            return Math.Abs(ticks - whole) < 1e-4 ? whole * _c.syminfo_minmove / _c.syminfo_pricescale : price;
        }

        /// <summary>The exits of entries that filled at the price a moment ago, where the price is already beyond the
        /// levels: stops first, then limits, each from the nearest level (measured).</summary>
        private void FillFresh(List<ExitLeg> fresh, double price)
        {
            var hits = new List<Trigger>();
            foreach (var leg in fresh)
                if (FreshTrigger(leg, price) is { } hit && hit.Cause != Cause.Trail)
                    hits.Add(hit);
            if (hits.Count == 0)
                return;
            _instant = true;
            foreach (var h in hits)
                if (h.Cause != Cause.Limit)
                    _instantStops.Add(h.Leg!);
            foreach (var h in hits.OrderBy(x => x.Cause == Cause.Limit).ThenBy(x => x.Beyond).ThenBy(x => x.Leg!.Seq).ToList())
            {
                _instantStops.Remove(h.Leg!);
                if (h.Leg!.Live)
                    FillTrigger(h, false);
            }
            EndInstant();
        }

        private Trigger? FreshTrigger(ExitLeg leg, double price)
        {
            int d = leg.Dir;
            if (LimitMet(price, leg.Limit, -d))
                return new Trigger { Leg = leg, Cause = Cause.Limit, Level = price, Price = price, Late = true, Beyond = Math.Abs(price - leg.Limit) };
            if (d > 0 ? price <= leg.Stop : price >= leg.Stop)
                return new Trigger { Leg = leg, Cause = Cause.Stop, Level = price, Price = price, Late = true, Beyond = Math.Abs(price - leg.Stop) };
            if (leg.Armed && leg.Offset == 0)
                return new Trigger { Leg = leg, Cause = Cause.Trail, Level = price, Price = price, Late = true };
            return null;
        }

        /// <summary>Fills a triggered order; <paramref name="gapped"/> when the bar's open has passed its level.</summary>
        private void FillTrigger(in Trigger t, bool gapped)
        {
            if (t.Leg is { } leg)
            {
                FillLeg(leg, t.Price, t.Cause);
                return;
            }
            var o = t.Order!;
            if (t.Cause == Cause.Stop && !double.IsNaN(o.Limit) && !LimitMet(t.Price, o.Limit, o.Direction))
            {
                // The stop of a stop-limit order has triggered below (above) its limit: it rests as a limit order now.
                o.StopTriggered = true;
                return;
            }
            // A stop-limit whose limit is marketable where its stop triggers fills there as a limit order, without slippage
            // (PyneCore lib/strategy _trigger_stop_limit, measured; TradingView's list of the pineforge probe
            // order-harbor-stop-limit-01: a buy stop at 1820.00 with its limit at 1822.78 and slippage 1 fills at 1820.00).
            _orders.Remove(o);
            Execute(o, t.Cause == Cause.Stop && double.IsNaN(o.Limit) ? Slip(t.Price, o.Direction) : t.Price, gapped);
        }

        /// <summary>Far more than a position of thousands of open trades needs, all closed on one way of the price.</summary>
        private const int MostFills = 100_000;

        /// <summary>
        /// Fills every stop, limit and trailing order the price reaches moving from a to b, in the order it reaches them.
        /// The orders of one level fill as one moment: stops before limits, then the queue, the exits of an entry that fills
        /// there last. The best price of a trail counts once the move is over: a trailing stop stands still while the price
        /// runs toward it.
        /// </summary>
        private void Walk(double a, double b)
        {
            // The segment keeps its direction after a fill, also one at its end (a second stop on the bar's low).
            bool up = b >= a, begun = false;
            TickTrails(a);
            for (int fills = 0; fills < MostFills; fills++)
            {
                if (!NextTrigger(a, b, up, out var next))
                {
                    if (begun)
                        EndInstant();
                    TickTrails(b);
                    return;
                }
                if (!begun || next.Level != a)
                {
                    if (begun)
                        EndInstant();
                    begun = true;
                    // The price goes on from the level the order triggered at; the slippage only moves the fill (TradingView's
                    // list of the pineforge probe bracket-compass-partial-ladder-01, slippage 1: two exits sharing a stop
                    // fill on the same bar).
                    a = next.Level;
                    StartLevel(a, b, up);
                }
                _instantStops.Remove((object?)next.Order ?? next.Leg!);
                FillTrigger(next, false);
            }
            throw new PineNotSupportedException($"more than {MostFills} fills on one way of the price within a bar");
        }

        /// <summary>
        /// The price has reached a level: its stops trigger together. An exit stop that stands behind the stop of an entry or
        /// order there keeps its quantity, so that it closes what that order left and opens the rest (measured on named
        /// exits; the exits of a call without from_entry for an entry filled later are cut as usual).
        /// </summary>
        private void StartLevel(double level, double b, bool up)
        {
            _instant = true;
            List<Trigger>? stops = null;
            foreach (var t in Reached(level, b, up))
                if (t.Level == level && t.Cause != Cause.Limit && !t.Late)
                    (stops ??= new List<Trigger>()).Add(t);
            if (stops is null)
                return;
            foreach (var t in stops)
                _instantStops.Add((object?)t.Order ?? t.Leg!);
            if (stops.Count < 2)
                return;
            bool behind = false;
            foreach (var t in stops.OrderBy(x => x.Seq).ToList())
            {
                if (t.Order is not null)
                    behind = true;
                else if (behind && !t.Leg!.ForLater)
                    Lock(t.Leg);
            }
        }

        private bool NextTrigger(double a, double b, bool up, out Trigger best)
        {
            best = default;
            bool found = false;
            foreach (var t in Reached(a, b, up))
                if (!found || t.Before(best))
                {
                    best = t;
                    found = true;
                }
            return found;
        }

        /// <summary>The orders the price reaches between a and b.</summary>
        private IEnumerable<Trigger> Reached(double a, double b, bool up)
        {
            bool On(double level) => up ? level >= a && level <= b : level <= a && level >= b;
            foreach (var o in _orders)
            {
                if (!double.IsNaN(o.Stop) && !o.StopTriggered)
                {
                    // A buy stop triggers when the price rises to it, a sell stop when it falls to it.
                    if (o.Direction > 0 == up && On(o.Stop))
                        yield return new Trigger { Order = o, Cause = Cause.Stop, Level = o.Stop, Price = o.Stop, Distance = Math.Abs(o.Stop - a) };
                }
                else if (!double.IsNaN(o.Limit) && o.Direction > 0 != up && LimitReach(o.Limit, o.Direction) is var reach && On(reach))
                    yield return new Trigger { Order = o, Cause = Cause.Limit, Level = reach, Price = o.Limit, Distance = Math.Abs(reach - a) };
            }
            foreach (var leg in StandingLegs())
            {
                if (!leg.Live)
                    continue;
                int d = leg.Dir;
                if (leg.Fresh)
                {
                    // Its entry filled at the price the walk stands at (the entry's own price counts, slippage included).
                    if (FreshTrigger(leg, leg.Fill!.Price) is { } late)
                    {
                        late.Level = a;
                        yield return late;
                        continue;
                    }
                }
                double stop = leg.Stop;
                var cause = Cause.Stop;
                if (leg.Trailing && leg.Offset == 0)
                {
                    // Without an offset the stop is the best price itself: it fills where the trail starts, or where the
                    // price stands once it runs (PyneCore lib/strategy _process_trailing_stop; TradingView's list of the
                    // pineforge probe bracket-exit-stop-limit-trail-same-bar-01).
                    if (leg.Armed)
                        yield return new Trigger { Leg = leg, Cause = Cause.Trail, Level = a, Price = a };
                    else if (d > 0 == up && On(leg.Activation))
                        yield return new Trigger { Leg = leg, Cause = Cause.Trail, Level = leg.Activation, Price = leg.Activation, Distance = Math.Abs(leg.Activation - a) };
                }
                else if (leg.Armed && (double.IsNaN(stop) || (d > 0 ? leg.Trail >= stop : leg.Trail <= stop)))
                {
                    stop = leg.Trail;
                    cause = Cause.Trail;
                }
                if (d < 0 == up && On(stop))
                    yield return new Trigger { Leg = leg, Cause = cause, Level = stop, Price = stop, Distance = Math.Abs(stop - a) };
                if (d > 0 == up && !double.IsNaN(leg.Limit) && LimitReach(leg.Limit, -d) is var target && On(target))
                    yield return new Trigger { Leg = leg, Cause = Cause.Limit, Level = target, Price = leg.Limit, Distance = Math.Abs(target - a) };
            }
        }
    }
}
