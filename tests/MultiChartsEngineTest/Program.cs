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
using PowerLanguage;
using PowerLanguage.VolumeProfile;
using QuantroLean.MultiChartsShim;

// The engine alone, fed with three sessions of ten one-minute bars: what a study of a portfolio signal reads of further data
// series (a 5-minute and a daily one) and of the chart's volume profile at each of its bars, and where its orders fill.
namespace PowerLanguage.Strategy
{
   public sealed class Probe : PortfolioSignalObject
   {
      public static readonly Dictionary<DateTime, string> Seen = new Dictionary<DateTime, string>(), Numbers = new Dictionary<DateTime, string>();
      private IOrderMarket _buy, _sell;
      public Probe(object ctx) : base(ctx) { }

      protected override void Create()
      {
         _buy = OrderCreator.MarketNextBar(new SOrderParameters(Contracts.Default, "in", EOrderAction.Buy));
         _sell = OrderCreator.MarketNextBar(new SOrderParameters(Contracts.Default, "out", EOrderAction.Sell));
      }

      protected override void CalcBar()
      {
         IInstrument five = BarsOfData(2), day = BarsOfData(3);
         var bar = Bars.CurrentBarAbsolute();
         var profile = VolumeProfile.ItemForBar(bar);
         Numbers[Bars.Time[0]] = Bars.CurrentBar + "/" + five.CurrentBar + "/" + day.CurrentBar;
         Seen[Bars.Time[0]] = FormattableString.Invariant($"5m {five.Time[0]:dd HH:mm} {five.Status} {five.Open[0]} {five.High[0]} {five.Close[0]} {five.Volume[0]}")
            + FormattableString.Invariant($" | day {day.Time[0]:dd HH:mm} {day.Status} {day.Close[0]}")
            + FormattableString.Invariant($" | profile {profile.BarsInterval.First}-{profile.BarsInterval.Second} {profile.POCForBar(bar)} {profile.LowVAForBar(bar)} {profile.HighVAForBar(bar)}")
            + FormattableString.Invariant($" {profile.Values.Sum(x => x.TotalValue)} {profile.Values.Sum(x => x.AskTradedValue)}");
         if (Bars.Time[0].Day == 3 && Bars.Time[0].Minute == 35) _buy.Send();
         if (Bars.Time[0].Day == 3 && Bars.Time[0].Minute == 38) _sell.Send();
      }
   }

   // orders at levels between two prices of a grid of quarters
   public sealed class Grid : SignalObject
   {
      private IOrderPriced _buyStop, _sellLimit, _buyLimit, _sellStop;
      private IOrderMarket _buy;
      public Grid(object ctx) : base(ctx) { }

      protected override void Create()
      {
         _buyStop = OrderCreator.Stop(new SOrderParameters(Contracts.Default, "a", EOrderAction.Buy));
         _sellLimit = OrderCreator.Limit(new SOrderParameters(Contracts.Default, "b", EOrderAction.Sell));
         _buyLimit = OrderCreator.Limit(new SOrderParameters(Contracts.Default, "c", EOrderAction.Buy));
         _sellStop = OrderCreator.Stop(new SOrderParameters(Contracts.Default, "d", EOrderAction.Sell));
         _buy = OrderCreator.MarketNextBar(new SOrderParameters(Contracts.Default, "e", EOrderAction.Buy));
      }

      protected override void CalcBar()
      {
         switch (Bars.Time[0].Minute)
         {
            case 31: _buyStop.Send(100.3); break;
            case 32: _sellLimit.Send(102.8); break;
            case 33: _buyLimit.Send(102.3); break;
            case 34: _sellStop.Send(101.7); break;
            case 35: _buy.Send(); break;
         }
         CurSpecOrdersMode = ESpecOrdersMode.PerContract;
         if (Bars.Time[0].Minute >= 35)
            GenerateStopLossPt(0.6);
      }
   }
}

namespace QuantroLean.Tests.MultiChartsEngine
{
   internal static class Program
   {
      private sealed class Fills : IMcOrderRouter
      {
         public readonly List<string> All = new List<string>();
         public void Route(int signedQuantity, double price, string tag) => All.Add(FormattableString.Invariant($"{signedQuantity} {price}"));
      }

      private static int _faults;

      private static void Check(string what, string expected, string got)
      {
         if (expected == got)
            return;
         _faults++;
         Console.WriteLine("FAIL " + what + Environment.NewLine + "   expected " + expected + Environment.NewLine + "   got      " + got);
      }

      private static int Main()
      {
         var streams = new List<McStream> { new McStream(2, EResolution.Minute, 5, 0), new McStream(3, EResolution.Day, 1, 0) };
         var fills = new Fills();
         var engine = new McEngine(typeof(PowerLanguage.Strategy.Probe), new Dictionary<string, string>(),
            new McSettings { PriceScale = 4, Streams = streams, SymbolName = "ES", Output = Console.WriteLine }, fills);
         for (var d = 0; d < 3; d++)
         {
            var open = new DateTime(2026, 2, 2, 9, 30, 0, DateTimeKind.Utc).AddDays(d);
            var close = open.AddMinutes(10);
            for (var m = 0; m < 10; m++)
               foreach (var (at, price, volume) in new[] { (1.0, 100 + d + m * 0.25, 10), (59.999, 100 + d + m * 0.25 + 0.25, 5) })
               {
                  var time = open.AddMinutes(m).AddSeconds(at);
                  engine.OnStreamTick(2, price, volume, open.AddMinutes(m / 5 * 5 + 5), open.AddMinutes(m / 5 * 5 + 5), m >= 5);
                  engine.OnStreamTick(3, price, volume, close, close, true);
                  engine.OnTick(time, price, volume, open.AddMinutes(m + 1), open.AddMinutes(m + 1), m == 9);
                  if (at > 59)
                     engine.CloseFormingBar();
               }
         }
         var seen = PowerLanguage.Strategy.Probe.Seen;
         string At(int day, int minute) => seen.TryGetValue(new DateTime(2026, 2, day, 9, minute, 0), out var x) ? x : "not calculated";

         // a study starts when each series has a bar: the first day ends at 09:40
         Check("first calculation", "02 09:40", seen.Keys.Min().ToString("dd HH:mm"));
         // between the ends of its bars a further series shows the last one that has ended, never the one in the making
         Check("day 3 09:31", "5m 02 09:40 None 101.25 102.5 102.5 75 | day 02 09:40 None 102.5 | profile 10-10 101 101 101.25 15 5", At(3, 31));
         Check("day 3 09:34", "5m 02 09:40 None 101.25 102.5 102.5 75 | day 02 09:40 None 102.5 | profile 10-13 101.25 101.25 101.75 60 50", At(3, 34));
         // a bar that ends with the bar of data 1 is there, closed
         Check("day 3 09:35", "5m 03 09:35 Close 101 102.25 102.25 75 | day 02 09:40 None 102.5 | profile 10-14 101.25 101.25 102.25 75 65", At(3, 35));
         // the value area: 70 % of 150 from the first price with 15 contracts up, two prices at a time
         Check("day 3 09:40", "5m 03 09:40 Close 102.25 103.5 103.5 75 | day 03 09:40 Close 103.5 | profile 10-19 101.25 101.25 102.75 150 140", At(3, 40));
         // [FIRST-CALCULATION] the bars count from the first calculation on, of each series
         Check("bar numbers", "1/1/1 2/1/1 5/1/1 6/2/1 11/3/2", string.Join(" ", new[] { (2, 40), (3, 31), (3, 34), (3, 35), (3, 40) }
            .Select(x => PowerLanguage.Strategy.Probe.Numbers[new DateTime(2026, 2, x.Item1, 9, x.Item2, 0)])));
         // orders of the calculation fill at the next bar's open
         Check("fills", "1 102.25, -1 103", string.Join(", ", fills.All));
         // [TICK-GRID] a level between two prices fills at the first price that reaches it
         fills = new Fills();
         engine = new McEngine(typeof(PowerLanguage.Strategy.Grid), new Dictionary<string, string>(),
            new McSettings { PriceScale = 4, SymbolName = "ES", Output = Console.WriteLine }, fills);
         var path = new[] { 100.0, 102, 104, 102, 100, 100, 98 };
         for (var m = 0; m < path.Length; m++)
         {
            var end = new DateTime(2026, 2, 2, 9, 31, 0, DateTimeKind.Utc).AddMinutes(m);
            engine.OnTick(end.AddSeconds(-59), m == 0 ? path[0] : path[m - 1], 1, end, end, m == path.Length - 1);
            engine.OnTick(end.AddMilliseconds(-1), path[m], 1, end, end, m == path.Length - 1);
            engine.CloseFormingBar();
         }
         Check("levels on the grid", "1 100.5, -1 103, 1 102.25, -1 101.5, 1 100, -1 99.25", string.Join(", ", fills.All));
         Console.WriteLine(_faults == 0 ? "OK: 8 checks" : _faults + " faults");
         return _faults == 0 ? 0 : 1;
      }
   }
}
