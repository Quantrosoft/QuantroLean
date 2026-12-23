/* MIT License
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

namespace QuantroLean.SierraShim
{
   /// <summary>The platform's rules for orders a study sends: which it ignores, what it cancels first, how it splits an entry
   /// with several targets.</summary>
   public sealed partial class SierraEngine
   {
      private const int Error = -1, SkippedRecalculation = -8999, SkippedOnePerBar = -8998, SkippedIndex = -8997;
      private const int BuyEntry = 1, SellEntry = 2, BuyExit = 3, SellExit = 4;
      private const double Unlimited = 1e9;                          // MaximumPositionAllowed until the study sets it
      private static readonly string[] s_actions = { "", "BuyEntry", "SellEntry", "BuyExit", "SellExit", "OCO" };

      private readonly int[] _lastBar = { -1, -1, -1, -1, -1, -1 };  // of the last successful order, by action
      private int _set = 1;                                          // numbers for OCO sets, links and families
      public readonly SortedDictionary<string, int> Refused = new SortedDictionary<string, int>(StringComparer.Ordinal);
      public int OrdersAccepted { get; private set; }

      private bool On(string field) => _study.Int(field) != 0;

      private int Refuse(int code, string why)
      {
         Refused[why] = Refused.TryGetValue(why, out var n) ? n + 1 : 1;
         return code;
      }

      private int Submit(int action, Ptr p, int index)
      {
         var o = new Fields(p, _orderType);
         if (_full) return Refuse(SkippedRecalculation, "during the full recalculation");
         var symbol = o.Text("Symbol");
         if (symbol != "" && !symbol.Equals(_config.Symbol, StringComparison.OrdinalIgnoreCase)) return Refuse(Error, "an order for another symbol");
         if (index < _from) return Refuse(SkippedIndex, "at a bar of the past");
         if (On("AllowOnlyOneTradePerBar") && _lastBar[action] == index) return Refuse(SkippedOnePerBar, "one order per bar");
         var done = action == 5 ? Pair(o) : action >= BuyExit ? Leave(o, action == SellExit) : Enter(o, action == BuyEntry);
         if (done <= 0) return done;
         _lastBar[action] = index;
         OrdersAccepted++;
         return done;
      }

      private int Enter(Fields o, bool buy)
      {
         var quantity = o["OrderQuantity"];
         if (quantity <= 0) return Refuse(Error, "an entry without a quantity");
         var side = buy ? 1 : -1;
         var position = side * _broker.Position;                     // counted in the direction of the order
         var net = side * (_broker.Sum(true) - _broker.Sum(false));
         var clear = On("CancelAllOrdersOnEntriesAndReversals") || On("CancelAllOrdersOnEntries");
         var turn = On("SupportReversals") && position < 0;
         if (!On("AllowMultipleEntriesInSameDirection") && (position > 0 || !clear && position + net > 0))
            return Refuse(Error, "a further entry in the same direction");
         if (!On("AllowEntryWithWorkingOrders") && _broker.Working.Count > 0) return Refuse(Error, "an entry while orders work");
         if (!On("AllowOppositeEntryWithOpposingPositionOrOrders") && !turn && (position < 0 || !clear && position + net < 0))
            return Refuse(Error, "an entry against the position");
         var most = _study.Number("MaximumPositionAllowed");
         if (most == Unlimited) _notes.Add("[NO-MAXIMUM] the study sets no MaximumPositionAllowed: its position is not limited");
         if ((turn ? 0 : clear ? position : position + net) + quantity > most + 1e-9) return Refuse(Error, "more than MaximumPositionAllowed");

         var type = o.Whole("OrderType");
         var price = o["Price1"];
         if (!Ready(type, ref price, buy)) return Refuse(Error, "an order without its price");
         var plan = Attached(o, buy, quantity, type == 0 ? (buy ? _broker.Ask : _broker.Bid) : price, "", out var wrong);
         if (wrong != null) return Refuse(Error, wrong);
         if (clear || turn && On("CancelAllOrdersOnReversals")) _broker.CancelAll();
         if (turn)
         {
            var rest = -position - _broker.Sum(buy, true);
            if (rest > 0) _broker.Start(_broker.Add(buy, OrderType.Market, rest, 0, 0, o.Text("TextTag"), "Reversal"));
         }
         else if (type == 0 && position < 0 && plan != null)
         {
            // [NEW-POSITION] what closes the old position gets no attached orders
            var closing = Math.Min(quantity, -position);
            _broker.Start(_broker.Add(buy, OrderType.Market, closing, 0, 0, o.Text("TextTag"), s_actions[buy ? BuyEntry : SellEntry]));
            if (quantity - closing < 1e-9) return (int)Math.Max(1, quantity);
            quantity -= closing;
            plan = Attached(o, buy, quantity, buy ? _broker.Ask : _broker.Bid, "", out _);
         }
         Send(o, buy, type, quantity, price, plan, "InternalOrderID", "", s_actions[buy ? BuyEntry : SellEntry], 0);
         return (int)Math.Max(1, quantity);
      }

      private bool Ready(int type, ref double price, bool buy)
      {
         switch (type)
         {
            case 0: return true;
            case 1 or 4 or 5:
               if (price == 0) price = buy ? _broker.Ask : _broker.Bid;
               return true;
            case 2 or 3 or >= 8 and <= 15: return price != 0;
            default: throw new SierraException("unsupported", "order type " + type);
         }
      }

      private int Leave(Fields o, bool buy)
      {
         var position = (buy ? -1 : 1) * _broker.Position;
         if (position <= 0) return Refuse(Error, "an exit without a position");
         var clear = On("CancelAllWorkingOrdersOnExit");
         var free = clear ? position : position - _broker.Sum(buy);
         if (free <= 1e-9) return Refuse(Error, "an exit while exit orders cover the position");
         var type = o.Whole("OrderType");
         var price = o["Price1"];
         if (!Ready(type, ref price, buy)) return Refuse(Error, "an order without its price");
         if (clear) _broker.CancelAll();
         var quantity = o["OrderQuantity"] <= 0 ? free : Math.Min(o["OrderQuantity"], free);
         Send(o, buy, type, quantity, price, null, "InternalOrderID", "", s_actions[buy ? SellExit : BuyExit], 0);
         return (int)Math.Max(1, quantity);
      }

      /// <summary>A buy and a sell order; the first that fills cancels the other. The rules of the entries do not apply.</summary>
      private int Pair(Fields o)
      {
         var type = o.Whole("OrderType");
         if (type is < 18 or > 20) return Refuse(-2, "SubmitOCOOrder with another order type");
         var quantity = o["OrderQuantity"];
         double buyAt = o["Price1"], sellAt = o["Price2"];
         if (quantity <= 0 || buyAt == 0 || sellAt == 0) return Refuse(Error, "an OCO order without quantity or prices");
         var one = type == 18 ? 2 : type == 19 ? 3 : 1;
         var first = Attached(o, true, quantity, buyAt, "", out var wrong);
         var second = Attached(o, false, quantity, sellAt, "_2", out var wrongToo);
         if ((wrong ?? wrongToo) != null) return Refuse(Error, wrong ?? wrongToo);
         var oco = _set++;
         // both orders are known before the first can fill
         var parts = Build(o, true, one, quantity, buyAt, first, "InternalOrderID", "", "OCO buy", oco);
         parts.AddRange(Build(o, false, one, quantity, sellAt, second, "InternalOrderID2", "_2", "OCO sell", oco));
         foreach (var part in parts)
            if (part.Status == OrderStatus.Open) _broker.Start(part);
         return (int)Math.Max(1, quantity);
      }

      private sealed class Group
      {
         public int Number;
         public double Quantity, Target, Stop;                       // distances from the fill, in the direction that makes sense
         public bool HasTarget, HasStop, FromAll;
         public int TargetType, StopType;
      }

      /// <summary>The attached orders of an entry by OCO group, null when it has none.</summary>
      private List<Group> Attached(Fields o, bool buy, double quantity, double from, string second, out string wrong)
      {
         wrong = null;
         if (o.Whole("DoNotUseAttachedOrders") != 0) return null;
         var side = buy ? 1 : -1;
         double Distance(string name, int way, out bool there)
         {
            double price = o[name + "Price" + second], offset = o[name + "Offset" + second];
            there = price != 0 || offset != 0;
            return offset != 0 ? offset : there ? (price - from) * side * way : 0;
         }
         var all = Distance("StopAll", -1, out var hasAll);
         var groups = new List<Group>();
         for (var i = 1; i <= 5; i++)
         {
            var g = new Group { Number = i, TargetType = o.Whole($"AttachedOrderTarget{i}Type"), Quantity = o[$"OCOGroup{i}Quantity"] };
            g.Target = Distance("Target" + i, 1, out g.HasTarget);
            if (hasAll && g.HasTarget) (g.Stop, g.HasStop, g.FromAll, g.StopType) = (all, true, true, o.Whole("AttachedOrderStopAllType"));
            else if (!hasAll) { g.Stop = Distance("Stop" + i, -1, out g.HasStop); g.StopType = o.Whole($"AttachedOrderStop{i}Type"); }
            if (g.HasTarget || g.HasStop) groups.Add(g);
         }
         if (groups.Count == 0)
         {
            if (hasAll) wrong = "StopAll without a target";
            else if (On("SupportAttachedOrdersForTrading"))
            {
               // [TRADE-WINDOW] the study leaves its exits to the attached orders the user has set up in the trade window
               var (target, stop) = (_config.WindowTarget * _config.TickSize, _config.WindowStop * _config.TickSize);
               if (target > 0 || stop > 0)
                  return new List<Group> { new Group { Number = 1, Quantity = quantity, Target = target, HasTarget = target > 0, Stop = stop, HasStop = stop > 0, TargetType = 1, StopType = 2 } };
               _notes.Add("[TRADE-WINDOW] the study uses the attached orders of the user's trade window: there are none");
            }
            return null;
         }
         var given = groups.Sum(g => g.Quantity);
         if (given == 0)
         {
            // [EVEN-GROUPS] without quantities the groups share the order, the first take what is left over
            var each = Math.Floor(quantity / groups.Count);
            var rest = quantity - each * groups.Count;
            foreach (var g in groups)
            {
               g.Quantity = each + Math.Min(1, rest);
               rest = Math.Max(0, rest - 1);
            }
            groups.RemoveAll(g => g.Quantity <= 0);
         }
         else if (Math.Abs(given - quantity) > 1e-9) wrong = "OCO group quantities that are not the order's";
         else groups.RemoveAll(g => g.Quantity <= 0);
         return groups;
      }

      private void Send(Fields o, bool buy, int type, double quantity, double price, List<Group> plan, string id, string second, string action, int oco)
      {
         foreach (var part in Build(o, buy, type, quantity, price, plan, id, second, action, oco)) _broker.Start(part);
      }

      /// <summary>The order, in as many parts as it has groups of attached orders.</summary>
      private List<Order> Build(Fields o, bool buy, int type, double quantity, double price, List<Group> plan, string id, string second, string action, int oco)
      {
         var parts = new List<Order>();
         var side = buy ? 1 : -1;
         var limit = o["Price2"];
         var beyond = o["StopLimitOrderLimitOffset"];
         if (oco != 0 || limit == 0) limit = price + side * beyond;
         var family = _set++;
         var link = plan != null && plan.Count > 1 ? _set++ : 0;
         var stops = plan != null && plan.Count > 1 && plan[0].FromAll ? _set++ : 0;
         foreach (var g in plan ?? new List<Group> { new Group { Quantity = quantity } })
         {
            var part = _broker.Add(buy, (OrderType)type, g.Quantity, price, limit, o.Text("TextTag"), action);
            part.TimeInForce = o.Whole("TimeInForce");
            (part.Link, part.Family, part.Oco) = (link, family, oco);
            if (type >= 8) Trailing(part, o, Math.Abs((_broker.Last - price)));
            if (parts.Count == 0) o.Whole(id, part.Id);
            parts.Add(part);
            if (plan == null) continue;
            part.Children = new List<Order>();
            var set = _set++;
            if (g.HasTarget) part.Children.Add(Child(part, g, true, set, o, "Target" + g.Number, second));
            if (g.HasStop) part.Children.Add(Child(part, g, false, set, o, g.FromAll ? "StopAll" : "Stop" + g.Number, second));
            if (stops != 0) part.Children[^1].Link = stops;          // StopAll: one stop in several parts
         }
         return parts;
      }

      private Order Child(Order parent, Group g, bool target, int set, Fields o, string name, string second)
      {
         var type = target ? g.TargetType : g.StopType;
         if (target ? type is not (1 or 4) : type is not (2 or 3 or >= 8 and <= 15)) throw new SierraException("unsupported", $"attached {(target ? "target" : "stop")} of order type {type}");
         var c = _broker.Add(!parent.Buy, (OrderType)type, g.Quantity, 0, 0, parent.Tag, name);
         c.Status = OrderStatus.PendingChild;
         (c.Parent, c.Family, c.Oco, c.Group, c.Attached, c.IsTarget, c.TimeInForce) = (parent.Id, parent.Family, set, g.Number, true, target, 2);
         c.Distance = target ? g.Target : g.Stop;
         if (!target)
         {
            var beyond = o["StopLimitOrderLimitOffsetForAttachedOrders"];
            c.Price2 = c.Sign * (beyond != 0 ? beyond : o["StopLimitOrderLimitOffset"]);
            if (type >= 8) Trailing(c, o, c.Distance);
            c.BreakEven = o.Whole("MoveToBreakEven", "Type");
            if (c.BreakEven > 2) throw new SierraException("unsupported", "MoveToBreakEven type " + c.BreakEven);
            c.BreakEvenOffset = o.Whole("MoveToBreakEven", "BreakEvenLevelOffsetInTicks");
            c.BreakEvenTrigger = o.Whole("MoveToBreakEven", "TriggerOffsetInTicks");
            c.BreakEvenGroup = o.Whole("MoveToBreakEven", "TriggerOCOGroup");
         }
         if (second == "" && o.Has(name + "InternalOrderID") && o.Whole(name + "InternalOrderID") is var had && (had == 0 || !_mine.Contains(had)))
            o.Whole(name + "InternalOrderID", c.Id);
         _mine.Add(c.Id);
         return c;
      }

      private readonly HashSet<int> _mine = new HashSet<int>();      // attached orders of the call: StopAll names the first one

      private static void Trailing(Order stop, Fields o, double distance)
      {
         var type = (int)stop.Type;
         stop.Trail = type is 10 or 11 or 14 or 15 && o["TriggeredTrailStopTrailPriceOffset"] != 0 ? o["TriggeredTrailStopTrailPriceOffset"] : distance;
         if (type is 10 or 11 or 14 or 15) stop.Trigger = o["TriggeredTrailStopTriggerPriceOffset"];
         else stop.Trails = true;
         if (type >= 12) stop.TrailStep = o["TrailStopStepPriceAmount"];
      }

      private int Flatten(bool cancel)
      {
         if (_full) return Refuse(0, "during the full recalculation");
         if (cancel) _broker.CancelAll();
         if (_broker.Position == 0) return 1;
         OrdersAccepted++;
         _broker.Start(_broker.Add(_broker.Position < 0, OrderType.Market, Math.Abs(_broker.Position), 0, 0, "", "Flatten"));
         return 1;
      }

      private int CancelOne(int id)
      {
         var o = _broker.Find(id);
         if (o == null || !o.Working && o.Status != OrderStatus.PendingChild) return Error;
         foreach (var x in _broker.Listed.Where(x => x == o || o.Link != 0 && x.Link == o.Link).ToArray()) _broker.Cancel(x);
         return 1;
      }

      private int Modify(Ptr p)
      {
         var f = new Fields(p, _orderType);
         var o = _broker.Find(f.Whole("InternalOrderID"));
         if (o == null || !o.Working) return Refuse(Error, "a change of an order that does not work");
         _broker.Change(o, f["Price1"], f["Price2"], f["OrderQuantity"]);
         return 1;
      }

      // ---- what a study asks about its trading --------------------------------------------------------------------------

      private int PositionOf(Ptr p, int index)
      {
         var f = new Fields(p, _positionType);
         f.Clear();
         if (_full && index < _bars - 1) return Error;
         var b = _broker;
         f.Text("Symbol", _config.Symbol);
         f["PositionQuantity"] = b.Position;
         f["PositionQuantityWithAllWorkingOrders"] = b.Position + b.Sum(true) - b.Sum(false);
         f["PositionQuantityWithExitWorkingOrders"] = b.Position + (b.Position < 0 ? b.Sum(true, true) : -b.Sum(false, true));
         f.Whole("WorkingOrdersExist", b.Working.Count > 0 ? 1 : 0);
         f.Whole("NonAttachedWorkingOrdersExist", b.Working.Any(o => !o.Attached) ? 1 : 0);
         f["AllWorkingBuyOrdersQuantity"] = b.Sum(true);
         f["AllWorkingSellOrdersQuantity"] = b.Sum(false);
         f["AveragePrice"] = b.Average;
         f["OpenProfitLoss"] = b.Open;
         f["CumulativeProfitLoss"] = b.Closed;
         f["DailyProfitLoss"] = b.DayProfit;
         f["PriorPositionQuantity"] = b.Prior;
         f.Whole("IsSimulated", 1);
         if (b.Position != 0)
         {
            f["PriceHighDuringPosition"] = b.High;
            f["PriceLowDuringPosition"] = b.Low;
            f["MaximumOpenPositionProfit"] = Math.Max(0, b.Money((b.Position > 0 ? b.High : b.Low) - b.Average, b.Position));
            f["MaximumOpenPositionLoss"] = Math.Min(0, b.Money((b.Position > 0 ? b.Low : b.High) - b.Average, b.Position));
         }
         if (b.Trades.Count > 0) (f["LastTradeProfitLoss"], f["LastTradeQuantity"]) = (b.Trades[^1].Profit, b.Trades[^1].Quantity);
         if (b.Fills.Count > 0)
         {
            var last = b.Fills[^1].Order;
            (f["LastFillPrice"], f["LastFillQuantity"]) = (last.Average, last.Quantity);
            f.Time("LastFillDateTime", last.FilledAt);
            f["TotalFilledQuantity"] = b.Filled;
            f["DailyTotalQuantityFilled"] = b.DayFilled;
         }
         f.Time("LastEntryDateTime", b.LastEntry);
         f.Time("LastExitDateTime", b.LastExit);
         return 1;
      }

      private int OrderOf(Order o, Ptr p)
      {
         if (o == null) return Error;
         var f = new Fields(p, _tradeOrderType);
         f.Clear();
         f.Whole("InternalOrderID", o.Id);
         f.Whole("ParentInternalOrderID", o.Parent);
         f.Whole("LinkID", o.Link);
         f.Whole("OCOSiblingInternalOrderID", o.Oco == 0 ? 0 : _broker.Listed.FirstOrDefault(x => x.Oco == o.Oco && x != o)?.Id ?? 0);
         f.Whole("OrderStatusCode", o.Status);
         f.Whole("BuySell", o.Buy ? 1 : 2);
         f.Whole("OrderTypeAsInt", (int)o.Type);
         f.Text("OrderType", o.Type.ToString());
         f.Text("Symbol", _config.Symbol);
         f.Text("TextTag", o.Tag);
         f.Text("OrderActionSource", o.Action);
         f.Text("LastActivityOrderActionSource", o.Action);
         f["Price1"] = o.Price1;
         f["Price2"] = o.Price2;
         f["OrderQuantity"] = o.Quantity;
         f["FilledQuantity"] = o.Filled;
         f["AvgFillPrice"] = o.Average;
         f["LastFillPrice"] = o.Average;
         f["LastFillQuantity"] = o.Filled;
         f["LastModifyPrice1"] = o.Price1;
         f["LastModifyQuantity"] = o.Quantity;
         f.Time("EntryDateTime", o.Entered);
         f.Time("LastActivityTime", o.Active);
         f.Time("LastFillDateTime", o.FilledAt);
         f.Whole("IsSimulated", 1);
         f.Whole("TimeInForce", o.TimeInForce);
         f.Whole("TargetChildInternalOrderID", o.Children?.FirstOrDefault(c => c.IsTarget)?.Id ?? 0);
         f.Whole("StopChildInternalOrderID", o.Children?.FirstOrDefault(c => !c.IsTarget)?.Id ?? 0);
         return 1;
      }

      private int FillOf(int i, Ptr p)
      {
         if (i < 0 || i >= _broker.Fills.Count) return 0;
         var (o, position, _) = _broker.Fills[i];
         var f = new Fields(p, _fillType);
         f.Clear();
         f.Text("Symbol", _config.Symbol);
         f.Whole("InternalOrderID", o.Id);
         f.Time("FillDateTime", o.FilledAt);
         f.Whole("BuySell", o.Buy ? 1 : 2);
         f["Quantity"] = o.Quantity;
         f["FillPrice"] = o.Average;
         f["TradePositionQuantity"] = position;
         f.Whole("IsSimulated", 1);
         return 1;
      }

      private int TradeOf(int i, Ptr p)
      {
         if (i < 0 || i >= _broker.Trades.Count) return 0;
         var t = _broker.Trades[i];
         var f = new Fields(p, _tradeType);
         f.Clear();
         f.Time("OpenDateTime", t.Opened);
         f.Time("CloseDateTime", t.Closed);
         f.Whole("TradeType", t.Side);
         f["TradeQuantity"] = f["MaxClosedQuantity"] = f["MaxOpenQuantity"] = t.Quantity;
         f["EntryPrice"] = t.Entry;
         f["ExitPrice"] = t.Exit;
         f["TradeProfitLoss"] = t.Profit;
         f["MaximumOpenPositionLoss"] = f["FlatToFlatMaximumOpenPositionLoss"] = Math.Min(0, t.Worst);
         f["MaximumOpenPositionProfit"] = f["FlatToFlatMaximumOpenPositionProfit"] = Math.Max(0, t.Best);
         f.Whole("IsTradeClosed", 1);
         return 1;
      }

      /// <summary>What the closed trades add up to, kept as they come in: a study may ask with every price.</summary>
      private sealed class Tally
      {
         public int Next, Day = -1, Trades, Wins, Losses, Longs, WinningLongs, WinningShorts;
         public double Won, Lost, Top, Bottom, Drawdown, Runup, Quantity, WorstDay;
         private int _day = -1;
         private double _daySum;
         private bool _any;

         public double WorstOfAll => _any ? Math.Min(0, Math.Min(WorstDay, _daySum)) : 0;

         public void Add(ClosedTrade t)
         {
            if (t.Day != _day) (WorstDay, _day, _daySum) = (Math.Min(WorstDay, _daySum), t.Day, 0);
            _any = true;
            _daySum += t.Profit;
            Trades++;
            Quantity += t.Quantity;
            if (t.Profit > 0) (Wins, Won) = (Wins + 1, Won + t.Profit);
            if (t.Profit < 0) (Losses, Lost) = (Losses + 1, Lost + t.Profit);
            if (t.Side > 0) Longs++;
            if (t.Side > 0 && t.Profit > 0) WinningLongs++;
            if (t.Side < 0 && t.Profit > 0) WinningShorts++;
            var sum = Won + Lost;
            (Top, Bottom) = (Math.Max(Top, sum), Math.Min(Bottom, sum));
            (Drawdown, Runup) = (Math.Min(Drawdown, sum - Top), Math.Max(Runup, sum - Bottom));
         }
      }

      private Tally _all = new Tally(), _today = new Tally();

      private Tally Count(bool today)
      {
         if (today && _today.Day != _broker.Day) _today = new Tally { Day = _broker.Day, Next = _today.Next };
         var t = today ? _today : _all;
         for (; t.Next < _broker.Trades.Count; t.Next++)
            if (!today || _broker.Trades[t.Next].Day == t.Day) t.Add(_broker.Trades[t.Next]);
         return t;
      }

      private int Statistics(int type, Ptr p)
      {
         var f = new Fields(p, _statisticsType);
         f.Clear();
         if (type is 2 or 5) return 1;                               // trades that are not simulated: none
         var t = Count(type >= 3);
         f["ClosedTradesProfitLoss"] = t.Won + t.Lost;
         f["ClosedTradesTotalProfit"] = t.Won;
         f["ClosedTradesTotalLoss"] = t.Lost;
         f["ProfitFactor"] = t.Lost == 0 ? 0 : t.Won / -t.Lost;
         (f["EquityPeak"], f["EquityValley"], f["MaximumDrawdown"], f["MaximumRunup"]) = (t.Top, t.Bottom, t.Drawdown, t.Runup);
         f.Whole("TotalTrades", t.Trades);
         f.Whole("TotalWinningTrades", t.Wins);
         f.Whole("TotalLosingTrades", t.Losses);
         f["PercentProfitable"] = t.Trades == 0 ? 0 : 100.0 * t.Wins / t.Trades;
         f["AverageTradeProfitLoss"] = t.Trades == 0 ? 0 : (t.Won + t.Lost) / t.Trades;
         f["AverageWinningTrade"] = t.Wins == 0 ? 0 : t.Won / t.Wins;
         f["AverageLosingTrade"] = t.Losses == 0 ? 0 : t.Lost / t.Losses;
         f["TotalQuantity"] = t.Quantity;
         f.Whole("LongTrades", t.Longs);
         f.Whole("ShortTrades", t.Trades - t.Longs);
         f["WinningLongTrades"] = t.WinningLongs;
         f["WinningShortTrades"] = t.WinningShorts;
         f["OpenPositionProfitLoss"] = _broker.Open;
         f["MaximumDailyLoss"] = t.WorstOfAll;
         return 1;
      }

      /// <summary>A struct of the study by the names of its fields.</summary>
      private readonly struct Fields
      {
         private readonly Seg _s;
         private readonly int _o;
         private readonly Rec _type;
         public Fields(Ptr p, Rec type) { _s = p.Safe; _o = p.O; _type = type; }

         public double this[string field]
         {
            get => _s.Double(_o + _type.At(field));
            set => _s.Double(_o + _type.At(field), value);
         }

         public bool Has(string field) => _type.ByName.ContainsKey(field);
         public int Whole(string field) => (int)_s.V[_o + _type.At(field)];
         public int Whole(string inner, string field) => (int)_s.V[_o + _type.At(inner) + _type.ByName[inner].Type.Rec.At(field)];
         public void Whole(string field, int value) => _s.V[_o + _type.At(field)] = value;
         public void Time(string field, long value) => _s.V[_o + _type.At(field)] = value;
         public string Text(string field) => (string)_s.Ref(_o + _type.At(field)) ?? "";
         public void Text(string field, string value) => _s.SetRef(_o + _type.At(field), value);
         public void Clear() => _s.Zero(_o, _type.Size);
      }
   }
}
