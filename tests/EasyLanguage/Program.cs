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
using System.Globalization;
using System.IO;
using System.Linq;
using PowerLanguage;
using QuantroLean.MultiChartsShim;

// Runs the translated strategy (compiled in, see EasyLanguageTest.csproj) on the bars of a file: one line per bar of data 1 with
// "yyyy-MM-ddTHH:mm open high low close volume last", four ticks per bar; data 2 is the same prices in 5-minute bars. Prints the
// strategy's own output and its fills.
namespace QuantroLean.Tests.EasyLanguage
{
   internal static class Program
   {
      private sealed class Fills : IMcOrderRouter
      {
         public readonly List<string> All = new List<string>();
         public void Route(int signedQuantity, double price, string tag) => All.Add(FormattableString.Invariant($"{signedQuantity} {price} {tag}"));
      }

      private static int Main(string[] args)
      {
         CultureInfo.DefaultThreadCurrentCulture = CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
         var type = typeof(Program).Assembly.GetTypes().Single(t => typeof(SignalObject).IsAssignableFrom(t) && !t.IsAbstract);
         var fills = new Fills();
         var engine = new McEngine(type, new Dictionary<string, string>(),
            new McSettings { PriceScale = 4, Streams = new List<McStream> { new McStream(2, EResolution.Minute, 5, 0) }, SymbolName = "ES", Output = Console.WriteLine }, fills);
         foreach (var line in File.ReadAllLines(args[0]))
         {
            var p = line.Split(' ');
            var start = DateTime.ParseExact(p[0], "yyyy-MM-ddTHH:mm", CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);
            var v = p.Skip(1).Select(x => double.Parse(x, CultureInfo.InvariantCulture)).ToArray();
            var last = v[5] > 0;
            var five = start.AddMinutes(5 - start.Minute % 5);
            for (var k = 0; k < 4; k++)
            {
               engine.OnStreamTick(2, v[k], v[4] / 4, five, five, last);
               engine.OnTick(start.AddSeconds(k * 19 + 1), v[k], v[4] / 4, start.AddMinutes(1), start.AddMinutes(1), last);
            }
            engine.CloseFormingBar();
         }
         Console.WriteLine("fills " + string.Join(" | ", fills.All));
         return 0;
      }
   }
}
