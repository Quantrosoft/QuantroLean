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
   internal enum OrderType { Market, Limit, Stop, StopLimit, Touched, LimitTouched, Trailing = 8, TrailingLimit, Triggered, TriggeredLimit, Step, StepLimit, TriggeredStep, TriggeredStepLimit }

   internal static class OrderStatus { public const int Open = 3, Filled = 6, Canceled = 7, PendingChild = 9; }

   internal sealed class Order
   {
      public int Id, Parent, Link, Oco, Family, Group, Status, TimeInForce, Day;   // Family: the attached orders of one entry
      public bool Buy, Attached, IsTarget;
      public OrderType Type;
      public double Price1, Price2, Quantity, Filled, Average;
      public string Tag = "", Action = "";
      public long Entered, Active, FilledAt;
      public double Distance;                                        // of an attached order from its parent's fill
      public double Trail, TrailStep, Trigger;                       // Trail 0 = the stop stays where it is
      public bool Trails;                                            // the trailing has begun
      public int BreakEven, BreakEvenOffset, BreakEvenTrigger, BreakEvenGroup;
      public double From;                                            // the parent's fill price
      public List<Order> Children;
      public int Sign => Buy ? 1 : -1;
      public bool Working => Status == OrderStatus.Open;
      public bool StopSide => Type is OrderType.Stop or OrderType.StopLimit or >= OrderType.Trailing;
      public bool WithLimit => Type is OrderType.StopLimit or OrderType.TrailingLimit or OrderType.TriggeredLimit or OrderType.StepLimit or OrderType.TriggeredStepLimit;
   }

   internal sealed class ClosedTrade
   {
      public long Opened, Closed;
      public int Side;
      public double Quantity, Entry, Exit, Profit, Worst, Best;
      public int Day;
   }

   /// <summary>The platform's trade simulation for one symbol: working orders, attached orders in OCO groups, one net position.
   /// The price walks from quote to quote; an order it passes fills on the way, a stop at its level plus half the spread, a limit
   /// at its price. A gap between two minutes fills a stop at the new quote.</summary>
   internal sealed class Broker
   {
      private readonly double _tick, _contract;
      private readonly Action<double, double, string> _trade;
      private readonly List<Order> _working = new List<Order>();
      private readonly Dictionary<int, Order> _byId = new Dictionary<int, Order>();
      private readonly List<(long Time, double Price, double Quantity, double High, double Low)> _lots = new List<(long, double, double, double, double)>();
      private int _next = 1;

      public readonly List<Order> Listed = new List<Order>();        // what the platform's order window shows
      public readonly List<ClosedTrade> Trades = new List<ClosedTrade>();
      public readonly List<(Order Order, double Position, int Day)> Fills = new List<(Order, double, int)>();
      public double Position, Average, Last, Bid, Ask, Prior, High, Low;
      public long Now, LastEntry, LastExit;
      public int Day;
      public double DayProfit, Closed, Filled, DayFilled;            // the last two: quantity filled in all and today

      public Broker(double tick, double contract, Action<double, double, string> trade) { _tick = tick; _contract = contract; _trade = trade; }

      public double Money(double points, double quantity) => points * quantity * _contract;
      public double Open => Position == 0 ? 0 : Money(Last - Average, Position);
      public IReadOnlyList<Order> Working => _working;
      public Order Find(int id) => _byId.TryGetValue(id, out var o) ? o : null;

      private double Eps => _tick * 1e-6;
      public double Grid(double price) => Math.Round(price / _tick, MidpointRounding.AwayFromZero) * _tick;

      /// <summary>What the working orders of a side add up to; two orders of one OCO group count once.</summary>
      public double Sum(bool buy, bool exits = false)
      {
         double sum = 0;
         for (var i = 0; i < _working.Count; i++)
         {
            var o = _working[i];
            if (o.Buy != buy || exits && !o.Attached && o.Buy != Position < 0) continue;
            var twice = false;
            for (var k = 0; k < i && o.Oco != 0 && !twice; k++) twice = _working[k].Oco == o.Oco && _working[k].Buy == buy && o.Attached;
            if (!twice) sum += o.Quantity;
         }
         return sum;
      }

      // ---- time and price ---------------------------------------------------------------------------------------------

      public void NewDay(int day)
      {
         Day = day;
         DayProfit = DayFilled = 0;
         foreach (var o in _working.ToArray())
            if (o.Working && o.TimeInForce <= 1 && o.Day < day) Cancel(o);
         // [ORDER-LIST] finished orders leave the list after a while
         Listed.RemoveAll(o => !o.Working && o.Status != OrderStatus.PendingChild && o.Day < day - 1);
      }

      /// <summary>The next quote. Gap: nothing was traded between this price and the one before.</summary>
      public void Move(double last, double bid, double ask, bool gap)
      {
         var from = Last;
         var half = (ask - bid) / 2;
         if (_working.Count > 0 && from != 0)
            while (true)
            {
               Order next = null;
               double level = 0;
               foreach (var o in _working)
               {
                  var at = Level(o, half);
                  var up = o.StopSide == o.Buy;                      // buy stops and sell limits wait for a higher price
                  if (up ? at > last + Eps : at < last - Eps) continue;
                  if (next != null && Math.Abs(at - from) >= Math.Abs(level - from)) continue;
                  (next, level) = (o, at);
               }
               if (next == null) break;
               if (!gap) from = Up(next) ? Math.Max(level, from) : Math.Min(level, from);
               // what the order meets: the quote on the way, behind a gap the new one
               if (gap) (Last, Bid, Ask) = (last, bid, ask);
               else (Last, Bid, Ask) = (from, Math.Round(from - half, 8), Math.Round(from + half, 8));
               if (next.Type is OrderType.Market or OrderType.Limit) Execute(next, next.Price1);
               else Check(next);
            }
         (Last, Bid, Ask) = (last, bid, ask);
         if (Position != 0)
         {
            High = Math.Max(High, last);
            Low = Math.Min(Low, last);
            for (var i = 0; i < _lots.Count; i++)
            {
               var l = _lots[i];
               _lots[i] = (l.Time, l.Price, l.Quantity, Math.Max(l.High, last), Math.Min(l.Low, last));
            }
         }
         foreach (var o in _working) Follow(o);

         static bool Up(Order o) => o.StopSide == o.Buy;
      }

      /// <summary>The last price at which an order fills or is triggered.</summary>
      private static double Level(Order o, double half) => o.Type == OrderType.Limit ? o.Price1 - o.Sign * half : o.Price1;

      private void Follow(Order o)
      {
         if (!o.StopSide) return;
         var way = -o.Sign;                                          // a sell stop protects a long position
         var gain = (Last - o.From) * way;
         if (o.BreakEven == 1 && o.From != 0 && gain >= o.BreakEvenTrigger * _tick - Eps) ToBreakEven(o);
         if (o.Trail <= 0) return;
         if (!o.Trails)
         {
            if (gain < o.Trigger - Eps) return;
            o.Trails = true;
         }
         var at = Last - way * o.Trail;
         if (o.TrailStep > 0) at = o.Price1 + way * Math.Floor((at - o.Price1) * way / o.TrailStep + 1e-9) * o.TrailStep;
         if ((at - o.Price1) * way > Eps) Shift(o, Grid(at));
      }

      private static void Shift(Order o, double price)
      {
         o.Price2 += price - o.Price1;
         o.Price1 = price;
      }

      private void ToBreakEven(Order o)
      {
         o.BreakEven = 0;
         var way = -o.Sign;
         var at = Grid(o.From + way * o.BreakEvenOffset * _tick);
         if ((at - o.Price1) * way > Eps) Shift(o, at);
      }

      // ---- orders -----------------------------------------------------------------------------------------------------

      public Order Add(bool buy, OrderType type, double quantity, double price1, double price2, string tag, string action)
      {
         var o = new Order
         {
            Id = _next++, Buy = buy, Type = type, Quantity = quantity, Price1 = Grid(price1), Price2 = Grid(price2), Tag = tag, Action = action,
            Entered = Now, Active = Now, Day = Day, Status = OrderStatus.Open, TimeInForce = 1,
         };
         _byId[o.Id] = o;
         Listed.Add(o);
         return o;
      }

      /// <summary>The order begins to work: at once when the price is there, else it waits.</summary>
      public void Start(Order o)
      {
         o.Status = OrderStatus.Open;
         _working.Add(o);
         Check(o);
      }

      private void Check(Order o)
      {
         if (o.Type == OrderType.Market) { Execute(o, o.Buy ? Ask : Bid); return; }
         if (o.StopSide)
         {
            if (o.Buy ? Last < o.Price1 - 2 * Eps : Last > o.Price1 + 2 * Eps) return;
            if (!o.WithLimit) { Execute(o, o.Buy ? Ask : Bid); return; }
            o.Type = OrderType.Limit;
            o.Price1 = o.Price2;
         }
         else if (o.Type is OrderType.Touched or OrderType.LimitTouched)
         {
            if (o.Buy ? Last > o.Price1 + 2 * Eps : Last < o.Price1 - 2 * Eps) return;
            if (o.Type == OrderType.Touched) { Execute(o, o.Buy ? Ask : Bid); return; }
            o.Type = OrderType.Limit;
            o.Price1 = o.Price2;
         }
         if (o.Buy ? Ask <= o.Price1 + Eps : Bid >= o.Price1 - Eps) Execute(o, o.Buy ? Ask : Bid);
      }

      public void Change(Order o, double price1, double price2, double quantity)
      {
         foreach (var other in o.Link == 0 ? new List<Order> { o } : Listed.Where(x => x.Link == o.Link && (x.Working || x.Status == OrderStatus.PendingChild)).ToList())
         {
            if (price1 != 0)
            {
               if (price2 == 0 && other.WithLimit) Shift(other, Grid(price1));
               else other.Price1 = Grid(price1);
            }
            if (price2 != 0) other.Price2 = Grid(price2);
            if (quantity > 0 && other == o) other.Quantity = quantity;
            other.Active = Now;
            if (other.Working) Check(other);
         }
      }

      public void Cancel(Order o)
      {
         if (!o.Working && o.Status != OrderStatus.PendingChild) return;
         o.Status = OrderStatus.Canceled;
         o.Active = Now;
         _working.Remove(o);
         if (o.Children != null && o.Filled == 0)
            foreach (var c in o.Children) Cancel(c);
      }

      public void CancelAll()
      {
         foreach (var o in _working.ToArray()) Cancel(o);
      }

      private void Execute(Order o, double price)
      {
         _working.Remove(o);
         o.Status = OrderStatus.Filled;
         o.Filled = o.Quantity;
         o.Average = price;
         o.FilledAt = o.Active = Now;
         Book(o.Sign * o.Quantity, price);
         Fills.Add((o, Position, Day));
         Filled += o.Quantity;
         DayFilled += o.Quantity;
         _trade(o.Sign * o.Quantity * _contract, price, o.Action);
         if (o.Oco != 0)                                             // an entry's own parts work on, its other side does not
            foreach (var x in _working.Where(x => x.Oco == o.Oco && (o.Attached || x.Buy != o.Buy)).ToArray()) Cancel(x);
         if (o.IsTarget)
            foreach (var x in _working.Where(x => x.Family == o.Family && x.BreakEven == 2 && x.BreakEvenGroup == o.Group - 1).ToArray()) ToBreakEven(x);
         if (o.Children == null) return;
         foreach (var c in o.Children)
         {
            if (c.Status != OrderStatus.PendingChild) continue;
            c.From = price;
            c.Active = Now;
            var at = Grid(price + (c.IsTarget ? o.Sign : -o.Sign) * c.Distance);
            c.Price2 = Grid(at + c.Price2);                          // a stop limit's limit, as a distance until now
            c.Price1 = at;
         }
         foreach (var c in o.Children)
            if (c.Status == OrderStatus.PendingChild) Start(c);
      }

      private void Book(double signed, double price)
      {
         Prior = Position;
         var left = Math.Abs(signed);
         var side = Math.Sign(signed);
         while (left > 1e-9 && _lots.Count > 0 && Math.Sign(Position) == -side)
         {
            // [FILL-TO-FILL] the oldest entry is closed first
            var l = _lots[0];
            var q = Math.Min(left, l.Quantity);
            var profit = Money((price - l.Price) * -side, q);
            Trades.Add(new ClosedTrade
            {
               Opened = l.Time, Closed = Now, Side = -side, Quantity = q, Entry = l.Price, Exit = price, Profit = profit, Day = Day,
               Best = Money(-side > 0 ? l.High - l.Price : l.Price - l.Low, q), Worst = Money(-side > 0 ? l.Low - l.Price : l.Price - l.High, q),
            });
            Closed += profit;
            DayProfit += profit;
            LastExit = Now;
            left -= q;
            Position += side * q;
            if (l.Quantity - q > 1e-9) _lots[0] = (l.Time, l.Price, l.Quantity - q, l.High, l.Low);
            else _lots.RemoveAt(0);
         }
         if (left > 1e-9)
         {
            if (_lots.Count == 0) Position = 0;
            _lots.Add((Now, price, left, price, price));
            Position += side * left;
            LastEntry = Now;
         }
         if (_lots.Count == 0) Position = 0;
         Average = _lots.Count == 0 ? 0 : _lots.Sum(l => l.Price * l.Quantity) / _lots.Sum(l => l.Quantity);
         High = Low = price;
      }
   }
}
