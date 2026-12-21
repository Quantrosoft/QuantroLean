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
using System.Globalization;

namespace QuantroLean.NinjaHost
{
   /// <summary>[TRADING-HOURS] One daily session window in exchange time, the "trading-hours" parameter: HH:mm-HH:mm. A
   /// chart of a future can be set to a trading hours template that covers only part of its trading day (the platform's
   /// "CME US Index Futures RTH" runs 09:30-17:00 New York time); the strategy then gets no data outside it, and its first
   /// bar of the session, its session end and its opening range are those of the window.</summary>
   public sealed class TradingWindow
   {
      public TimeSpan Begin { get; }
      public TimeSpan End { get; }
      public int EndMinute => (int)End.TotalMinutes;

      private TradingWindow(TimeSpan begin, TimeSpan end)
      {
         Begin = begin;
         End = end;
      }

      /// <summary>Null for an empty text: the instrument's own trading day.</summary>
      public static TradingWindow Parse(string text)
      {
         if (string.IsNullOrWhiteSpace(text)) return null;
         var parts = text.Split('-');
         if (parts.Length != 2
             || !TimeSpan.TryParseExact(parts[0].Trim(), "hh\\:mm", CultureInfo.InvariantCulture, out var begin)
             || !TimeSpan.TryParseExact(parts[1].Trim(), "hh\\:mm", CultureInfo.InvariantCulture, out var end)
             || begin >= end)
            throw new ArgumentException($"[NINJAHOST] parameter 'trading-hours' = '{text}': expected HH:mm-HH:mm in exchange "
               + "time, the begin before the end (a window over midnight is not supported).");
         return new TradingWindow(begin, end);
      }

      /// <summary>True for a time of day from the begin on and before the end.</summary>
      public bool Contains(DateTime exchangeTime) => exchangeTime.TimeOfDay >= Begin && exchangeTime.TimeOfDay < End;

      public override string ToString()
         => Begin.ToString("hh\\:mm", CultureInfo.InvariantCulture) + "-" + End.ToString("hh\\:mm", CultureInfo.InvariantCulture);
   }
}
