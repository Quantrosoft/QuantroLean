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
using System.Globalization;
using System.Linq;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [SESSION-BARS], [TRADING-CALENDAR] time() and time_close() on the bars TradingView gave these times for. The values are
    /// measurements of PyneSys (PyneCore tests/t01_lib/t02_session and t03_time) and of the author of pine-compat-runtime
    /// (docs/evidence/strategy-library-20261010); the cases are our own. A case names a symbol, a chart, the opens of its bars
    /// (the last one is the current bar), the call and the open and close it answers, in the exchange's time zone ("Z": UTC;
    /// "na"; "-" where only the other one was measured).
    /// </summary>
    internal static class Sessions
    {
        private sealed record Case(string Symbol, string Chart, string Bars, string Timeframe, string Open, string Close,
            string? Session = null, string? Zone = null, int Back = 0, int Steps = 0);

        private const string NY = "America/New_York";

        public static void Run(Action<string, bool> check)
        {
            void Block(string name, params Case[] cases)
            {
                bool all = true;
                foreach (var c in cases)
                {
                    var chart = Chart(c.Symbol, c.Chart, c.Bars);
                    string open = Call(chart, c, P.time), close = Call(chart, c, P.time_close);
                    if ((c.Open == "-" || Same(chart, c.Open, open)) && (c.Close == "-" || Same(chart, c.Close, close)))
                        continue;
                    all = false;
                    Console.WriteLine($"  {c}\n    gives {open} / {close}");
                }
                check($"{name} ({cases.Length} calls)", all);
            }

            Block("time: the bar of a higher timeframe on an hourly chart",
                new("EURUSD", "60", "2025-11-21 16:00", "60", "2025-11-21 16:00", "2025-11-21 17:00"),
                new("EURUSD", "60", "2025-11-21 16:00", "", "2025-11-21 16:00", "2025-11-21 17:00"),
                new("EURUSD", "60", "2025-11-21 16:00", "240", "2025-11-21 13:00", "2025-11-21 17:00"),
                new("EURUSD", "60", "2025-11-21 16:00", "1D", "2025-11-20 17:00", "2025-11-21 17:00"),
                new("EURUSD", "60", "2025-11-21 16:00", "1W", "2025-11-16 17:00", "2025-11-23 17:00"),
                new("EURUSD", "60", "2025-11-21 16:00", "1M", "2025-11-02 17:00", "2025-11-30 17:00"),
                new("EURUSD", "60", "2025-11-23 17:00", "240", "2025-11-23 17:00", "2025-11-23 21:00"),
                new("EURUSD", "60", "2025-11-23 17:00", "1D", "2025-11-23 17:00", "2025-11-24 17:00"),
                new("BTCUSD", "60", "2026-02-13 03:00", "240", "2026-02-13 01:00", "2026-02-13 05:00"),
                new("BTCUSD", "60", "2026-02-13 03:00", "W", "2026-02-08 17:00", "2026-02-15 17:00"),
                new("BTCUSD", "60", "2026-02-13 03:00", "M", "2026-01-31 17:00", "2026-02-28 17:00"),
                new("AAPL.CFD", "60", "2025-08-29 15:30", "D", "2025-08-29 09:30", "2025-08-29 16:00"),
                new("AAPL.CFD", "60", "2025-08-29 15:30", "W", "2025-08-25 09:30", "2025-09-01 09:30"),
                new("AAPL.CFD", "60", "2025-08-29 15:30", "M", "2025-08-01 09:30", "2025-09-01 09:30"));

            Block("time: a period of several days, weeks or months",
                new("EURUSD", "60", "2026-09-23 18:00", "2D", "2026-09-23 17:00", "2026-09-27 17:00"),
                new("EURUSD", "60", "2026-09-23 18:00", "3D", "2026-09-22 17:00", "2026-09-27 17:00"),
                new("EURUSD", "60", "2026-09-23 18:00", "2W", "2026-09-13 17:00", "2026-09-27 17:00"),
                new("EURUSD", "60", "2026-09-23 18:00", "3M", "2026-06-30 17:00", "2026-09-30 17:00"),
                new("EURUSD", "60", "2026-09-23 18:00", "12M", "2025-12-31 17:00", "2026-12-31 17:00"),
                new("EURUSD", "D", "2025-11-20 17:00", "2D", "2025-11-20 17:00", "2025-11-24 17:00"),
                new("EURUSD", "2D", "2025-11-20 17:00", "2D", "2025-11-20 17:00", "2025-11-24 17:00"));

            Block("time: a break between two sessions, and the closes on a daily chart",
                new("GOLD", "60", "2025-11-21 16:00", "D", "2025-11-20 18:00", "2025-11-21 17:00"),
                new("GOLD", "60", "2025-11-21 16:00", "2D", "2025-11-20 18:00", "2025-11-24 18:00"),
                new("GOLD", "60", "2025-11-21 16:00", "W", "2025-11-16 18:00", "2025-11-23 18:00"),
                new("GOLD", "60", "2025-11-21 16:00", "M", "2025-11-02 18:00", "2025-11-30 18:00"),
                new("GOLD", "D", "2025-11-20 18:00", "", "-", "2025-11-21 17:00"),
                new("GOLD", "D", "2025-11-20 18:00", "2D", "-", "2025-11-24 17:00"),
                new("GOLD", "D", "2025-11-20 18:00", "W", "-", "2025-11-21 17:00"),
                new("GOLD", "D", "2025-11-20 18:00", "M", "-", "2025-11-28 17:00"),
                new("EURUSD", "D", "2025-11-20 17:00", "W", "2025-11-16 17:00", "2025-11-21 17:00"),
                new("EURUSD", "D", "2025-11-20 17:00", "M", "-", "2025-11-28 17:00"),
                new("EURUSD", "W", "2025-11-16 17:00", "", "2025-11-16 17:00", "2025-11-21 17:00"),
                new("EURUSD", "W", "2025-11-16 17:00", "M", "2025-11-02 17:00", "-"),
                new("EURUSD", "M", "2025-11-02 17:00", "", "2025-11-02 17:00", "2025-11-28 17:00"));

            Block("time: the day the clocks change",
                new("BTCUSD", "60", "2026-03-08 15:00", "", "-", "2026-03-08 16:00"),
                new("BTCUSD", "60", "2026-03-08 15:00", "D", "2026-03-07 17:00", "2026-03-08 17:00"),
                new("BTCUSD", "60", "2026-03-08 15:00", "240", "2026-03-08 14:00", "2026-03-08 17:00"));

            Block("time: a timeframe below the chart's",
                new("BTCUSDT", "5", "2026-10-11 09:30", "30S", "2026-10-11 09:30", "2026-10-11 09:30:30"),
                new("BTCUSDT", "5", "2026-10-11 12:45", "1", "2026-10-11 12:45", "2026-10-11 12:46"),
                new("EURUSD", "D", "2025-11-20 17:00", "60", "2025-11-20 17:00", "2025-11-21 17:00"),
                new("EURUSD", "D", "2025-11-20 17:00", "240", "2025-11-20 17:00", "2025-11-21 17:00"),
                new("EURUSD", "W", "2025-11-16 17:00", "60", "2025-11-16 17:00", "2025-11-17 17:00"),
                new("EURUSD", "M", "2025-11-02 17:00", "1", "2025-11-02 17:00", "2025-11-03 17:00"),
                new("BTCUSDT", "M", "2026-09-01 00:00;2026-10-01 00:00", "30S", "2026-10-01 00:00", "2026-10-02 00:00"),
                new("BTCUSDT", "M", "2026-09-01 00:00;2026-10-01 00:00", "D", "2026-10-01 00:00", "2026-10-02 00:00"),
                new("BTCUSDT", "M", "2026-09-01 00:00;2026-10-01 00:00", "W", "2026-09-28 00:00", "2026-10-05 00:00"),
                new("BTCUSDT", "M", "2026-09-01 00:00;2026-10-01 00:00", "D", "-", "2026-09-02 00:00", Back: 1),
                new("AAPL", "D", "2026-10-08 09:30;2026-10-09 09:30", "1", "2026-10-09 09:30", "2026-10-09 16:00"));

            Block("time: bars_back",
                new("EURUSD", "60", "2023-01-06 14:00;2023-01-06 15:00;2023-01-06 16:00;2023-01-08 17:00", "", "2023-01-06 16:00", "2023-01-06 17:00", Back: 1),
                new("EURUSD", "60", "2023-01-06 14:00;2023-01-06 15:00;2023-01-06 16:00;2023-01-08 17:00", "", "2023-01-06 14:00", "-", Back: 3),
                new("EURUSD", "60", "2023-01-06 14:00;2023-01-06 15:00;2023-01-06 16:00;2023-01-08 17:00", "D", "2023-01-05 17:00", "2023-01-06 17:00", Back: 1),
                new("EURUSD", "60", "2023-01-06 14:00;2023-01-06 15:00;2023-01-06 16:00;2023-01-08 17:00", "D", "2023-01-04 17:00", "-", Back: 1, Steps: 1),
                new("EURUSD", "60", "2023-01-06 14:00;2023-01-06 15:00;2023-01-06 16:00;2023-01-08 17:00", "60", "2023-01-06 14:00", "-", Back: 2, Steps: 1),
                new("EURUSD", "60", "2023-01-06 16:00;2023-01-08 17:00", "60", "2023-01-08 17:00", "2023-01-08 18:00", Back: 1, Steps: -1),
                new("EURUSD", "60", "2023-01-01 17:00;2023-01-01 19:00", "", "2023-01-01 17:00", "2023-01-01 18:00", Back: 1),
                new("EURUSD", "60", "2023-01-01 17:00;2023-01-01 19:00", "", "na", "na", Back: 3),
                new("EURUSD", "60", "2023-01-06 16:00", "", "2023-01-08 17:00", "2023-01-08 18:00", Back: -1),
                new("EURUSD", "60", "2023-01-06 16:00", "60", "2023-01-08 19:00", "-", Back: -3),
                new("EURUSD", "60", "2023-01-06 16:00", "D", "2023-01-08 17:00", "2023-01-09 17:00", Back: -1),
                new("EURUSD", "60", "2023-01-01 17:00", "", "2023-01-01 18:00", "-", Back: -1),
                new("EURUSD", "60", "2024-12-24 16:00", "", "2024-12-24 17:00", "-", Back: -1),
                new("EURUSD", "60", "2024-12-24 16:00", "D", "-", "2024-12-25 17:00", Back: -1),
                new("AAPL", "D", "2026-10-08 09:30;2026-10-09 09:30", "D", "-", "2026-10-08 16:00", Back: 1),
                new("AAPL", "D", "2026-10-08 09:30;2026-10-09 09:30", "D", "2026-10-12 09:30", "-", Back: -1));

            Block("time: timeframe_bars_back over the symbol's schedule",
                new("EURUSD", "60", "2025-11-16 17:00", "60", "2025-11-14 16:00", "2025-11-14 17:00", Steps: 1),
                new("EURUSD", "60", "2025-11-16 18:00", "60", "2025-11-16 17:00", "2025-11-16 18:00", Steps: 1),
                new("EURUSD", "60", "2025-11-16 17:00", "D", "2025-11-13 17:00", "2025-11-14 17:00", Steps: 1),
                new("EURUSD", "60", "2025-11-16 17:00", "D", "2025-11-12 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2025-11-16 17:00", "60", "2025-11-13 17:00", "2025-11-14 17:00", Steps: 1),
                new("AAPL.CFD", "60", "2025-09-02 10:30", "D", "2025-09-01 09:30", "2025-09-01 16:00", Steps: 1),
                new("AAPL.CFD", "60", "2025-09-02 10:30", "D", "2025-08-29 09:30", "-", Steps: 2),
                new("AAPL.CFD", "60", "2025-11-17 10:30", "D", "2025-11-14 09:30", "-", Steps: 1),
                new("AAPL.CFD", "60", "2025-11-17 10:30", "M", "2025-10-01 09:30", "-", Steps: 1),
                new("GOLD", "60", "2025-09-30 18:00", "D", "2025-09-29 18:00", "2025-09-30 17:00", Steps: 1),
                new("GOLD", "60", "2025-09-30 18:00", "M", "2025-08-31 18:00", "-", Steps: 1),
                new("BTCUSDT", "M", "2026-10-01 00:00", "D", "-", "2026-10-01 00:00", Steps: 1),
                new("BTCUSDT", "M", "2026-10-01 00:00", "D", "-", "2026-10-03 00:00", Steps: -1),
                new("BTCUSDT", "M", "2026-10-01 00:00", "W", "-", "2026-09-28 00:00", Steps: 1),
                new("BTCUSDT", "M", "2026-10-01 00:00", "W", "-", "2026-10-12 00:00", Steps: -1),
                new("BTCUSDT", "D", "2026-10-11 00:00", "1", "2026-10-10 00:00", "-", Steps: 1),
                new("BTCUSDT", "D", "2026-10-11 00:00", "1", "2026-10-11 00:00", "-", Steps: -2),
                new("AAPL", "D", "2026-10-08 09:30;2026-10-09 09:30", "1", "2026-10-08 09:30", "2026-10-08 16:00", Steps: 2),
                new("AAPL", "D", "2026-10-08 09:30;2026-10-09 09:30", "1", "2026-10-09 09:30", "2026-10-09 16:00", Steps: -1),
                new("AAPL", "D", "2026-10-08 09:30;2026-10-09 09:30", "60", "2026-10-08 09:30", "2026-10-08 16:00", Steps: 1));

            Block("time: timeframe_bars_back at the turn of the year",
                new("EURUSD", "D", "2020-01-05 17:00", "3W", "2019-12-29 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2020-01-12 17:00", "3W", "2019-12-08 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2020-01-12 17:00", "3W", "2019-11-17 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2020-01-19 17:00", "3W", "2019-12-29 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2018-12-31 17:00", "W", "2018-12-30 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2018-12-31 17:00", "W", "2018-12-23 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2019-12-31 17:00", "W", "2019-12-22 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2019-12-08 17:00", "52W", "2018-12-30 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2019-12-08 17:00", "52W", "2017-12-31 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2019-12-15 17:00", "52W", "2017-12-31 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2019-12-15 17:00", "52W", "2017-01-01 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2019-12-15 17:00", "3W", "2020-01-05 17:00", "-", Steps: -1),
                new("EURUSD", "D", "2019-12-08 17:00", "3W", "2019-12-29 17:00", "-", Steps: -1),
                new("EURUSD", "D", "2020-03-01 17:00", "5M", "2019-06-02 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2020-03-31 17:00", "5M", "2019-10-31 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2019-09-01 17:00", "5M", "2019-12-31 17:00", "-", Steps: -1),
                new("EURUSD", "D", "2016-05-31 17:00", "M", "2016-05-01 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2019-12-26 17:00", "2D", "2019-12-24 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2019-12-26 17:00", "2D", "2019-12-30 17:00", "-", Steps: -1),
                new("EURUSD", "D", "2000-01-02 17:00", "D", "1999-12-28 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2000-01-02 17:00", "D", "1999-12-27 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2000-01-02 17:00", "D", "1999-12-23 17:00", "-", Steps: 4),
                new("EURUSD", "D", "2001-01-01 17:00", "D", "2000-12-31 17:00", "-", Steps: 1),
                new("EURUSD", "D", "2001-01-01 17:00", "D", "2000-12-31 17:00", "-", Steps: 2),
                new("EURUSD", "D", "2001-01-01 17:00", "D", "2000-12-28 17:00", "-", Steps: 3),
                new("EURUSD", "D", "2001-01-01 17:00", "D", "2000-12-27 17:00", "-", Steps: 4),
                new("EURUSD", "D", "2000-12-28 17:00", "D", "2000-12-31 17:00", "-", Steps: -1),
                new("EURUSD", "D", "2000-12-28 17:00", "D", "2000-12-31 17:00", "-", Steps: -2),
                new("EURUSD", "D", "2000-12-28 17:00", "D", "2001-01-01 17:00", "-", Steps: -3),
                new("EURUSD", "D", "1999-12-30 17:00", "D", "2000-01-02 17:00", "-", Steps: -1),
                new("EURUSD", "D", "1999-12-30 17:00", "D", "2000-01-03 17:00", "-", Steps: -2));

            const string mlk = "2025-12-29 09:30;2025-12-30 09:30;2025-12-31 09:30;2026-01-02 09:30;2026-01-05 09:30;2026-01-16 09:30;2026-01-20 09:30;2026-01-20 10:30";
            Block("time: a week and a month that begin with a holiday",
                new("AAPL", "60", mlk, "W", "2026-01-20 09:30", "-"),
                new("AAPL", "60", mlk, "M", "2026-01-02 09:30", "-"),
                new("AAPL", "60", "2025-12-30 09:30;2025-12-31 09:30", "M", "2025-12-01 09:30", "-"),
                new("AAPL.CFD", "60", mlk, "W", "2026-01-19 09:30", "-"),
                new("AAPL.CFD", "60", mlk, "M", "2026-01-01 09:30", "-"));

            // The current bar is the last of a trading day, Friday 09.10.2026, on the hourly chart 15:30.
            const string days = "2026-10-05 09:30;2026-10-06 09:30;2026-10-07 09:30;2026-10-08 09:30;2026-10-09 09:30";
            const string hours = days + ";2026-10-09 10:30;2026-10-09 11:30;2026-10-09 12:30;2026-10-09 13:30;2026-10-09 14:30;2026-10-09 15:30";
            Block("time: the hours of a session count from its open and end with it",
                new("BTCUSDT", "30", "2025-06-10 12:00", "60", "2025-06-10 11:30", "2025-06-10 12:30", "0930-1600"),
                new("BTCUSDT", "30", "2025-06-10 15:30", "60", "2025-06-10 15:30", "2025-06-10 16:00", "0930-1600"),
                new("BTCUSDT", "30", "2025-06-10 11:00", "60", "2025-06-10 11:00", "2025-06-10 11:30", "0900-1130"),
                new("BTCUSDT", "30", "2025-06-10 10:00", "30", "2025-06-10 09:45", "2025-06-10 10:15", "0945-1015"),
                new("BTCUSDT", "30", "2025-06-10 09:30", "30", "na", "na", "0945-1015"),
                new("AAPL", "60", hours, "60", "2026-10-09 15:00", "2026-10-09 16:00", "1500-1600", NY),
                new("AAPL", "60", hours, "30", "2026-10-09 15:15", "2026-10-09 15:45", "1515-1600", NY),
                new("AAPL", "60", hours, "60", "na", "na", "0930-0945", NY),
                new("EURUSD", "60", "2025-11-18 18:00", "60", "2025-11-18 18:00", "2025-11-18 19:00", "0000-2359"),
                new("EURUSD", "60", "2025-11-18 18:00", "60", "-", "2025-11-18 18:59", "0000-2359", "UTC"));

            Block("time: offsets by the bars of a session",
                new("AAPL", "60", hours, "60", "2026-10-08 15:00", "-", "1500-1600", NY, Steps: 1),
                new("AAPL", "60", hours, "30", "2026-10-09 15:00", "-", "1500-1600", NY, Steps: 1),
                new("AAPL", "60", hours, "30", "-", "2026-10-10 15:30", "1500-1600", NY, Steps: -1),
                new("AAPL", "60", hours, "60", "2026-10-09 09:00", "-", "0900-1000,1500-1600", NY, Steps: 1),
                new("AAPL", "60", hours, "1", "2026-10-09 09:43", "-", "0930-0945", NY, Steps: 1),
                new("AAPL", "60", hours, "1", "2026-10-10 09:31", "-", "0930-0945", NY, Steps: -1),
                new("AAPL", "60", hours, "60", "2026-10-08 09:30", "-", "0930-0945", NY, Steps: 1),
                new("AAPL", "60", hours, "60", "2026-10-11 09:30", "-", "0930-0945", NY, Steps: -1),
                new("AAPL", "60", hours, "60", "2026-10-07 16:00", "-", "1600-1700", NY, Steps: 1),
                new("AAPL", "60", hours, "60", "2026-10-10 16:00", "-", "1600-1700", NY, Steps: -1),
                new("AAPL", "60", hours, "1", "2026-10-09 16:01", "-", "1600-1700", NY, Steps: -1),
                new("BTCUSD", "30", "2026-09-25 12:00", "60", "2026-09-25 10:00", "-", "0900-1130", Steps: 1),
                new("BTCUSD", "30", "2026-09-25 12:00", "60", "2026-09-24 11:00", "-", "0900-1130", Steps: 3));

            Block("time: an intraday session on a daily chart is the whole run",
                new("AAPL", "D", days, "1", "na", "na", "1500-1600", NY),
                new("AAPL", "D", days, "1", "2026-10-09 09:30", "2026-10-09 09:45", "0930-0945", NY, Steps: -1),
                new("AAPL", "D", days, "1", "2026-10-07 09:30", "-", "0930-0945", NY, Steps: 16),
                new("AAPL", "D", days, "1", "2026-10-10 09:30", "-", "0930-0945", NY, Steps: -16),
                new("AAPL", "D", days, "1", "2026-10-12 09:30", "-", "0930-0945:23456", NY, Steps: -16),
                new("AAPL", "D", days, "1", "2026-10-09 15:00", "2026-10-09 16:00", "1500-1600", NY, Steps: -1),
                new("AAPL", "D", days, "1", "2026-10-09 00:00", "2026-10-10 00:00", "24x7", NY),
                new("AAPL", "D", days, "1", "2026-10-09 09:00", "2026-10-09 10:00", "0900-1000,1500-1600", NY),
                new("AAPL", "D", days, "1", "2026-10-08 15:00", "2026-10-08 16:00", "0900-1000,1500-1600", NY, Steps: 31),
                new("AAPL", "D", days, "1", "2026-10-08 18:00", "2026-10-09 10:00", "1800-1000:23456", NY),
                new("AAPL", "D", days, "1", "2026-10-08 17:00", "2026-10-09 17:00", "1700-1700:23456", NY),
                new("AAPL", "D", days, "1", "2026-10-07 09:30", "-", "0930-0945", NY, Back: 1, Steps: 1),
                new("EURUSD", "D", "2025-11-20 17:00", "60", "2025-11-20 00:00", "-", "0000-2359"),
                new("EURUSD", "D", "2025-11-20 17:00", "60", "-", "2025-11-20 18:59", "0000-2359", "UTC"),
                new("EURUSD", "D", "2025-11-20 17:00", "60", "na", "na", "1000-1400"),
                new("BTCUSDT", "M", "2026-10-01 00:00", "30S", "-", "2026-10-01 00:01", "0000-0001"),
                new("BTCUSDT", "M", "2026-10-01 00:00", "30S", "na", "na", "0001-0002"));

            Block("time: the day, the week and the month of a session",
                new("AAPL", "D", days, "D", "2026-10-08 09:30", "2026-10-08 09:45", "0930-0945", NY, Steps: 1),
                new("AAPL", "D", days, "D", "2026-10-09 09:00", "2026-10-09 16:00", "0900-1000,1500-1600", NY),
                new("AAPL", "60", hours, "D", "2026-10-09 09:00", "2026-10-09 16:00", "0900-1000,1500-1600", NY, Back: 3),
                new("AAPL", "60", hours, "D", "2026-10-08 17:00", "2026-10-09 17:00", "1700-1700:23456", NY),
                new("AAPL", "D", days, "W", "2026-10-05 09:30", "2026-10-09 09:45", "0930-0945:23456", NY),
                new("AAPL", "D", days, "W", "2026-10-04 18:00", "2026-10-09 10:00", "1800-1000:23456", NY),
                new("AAPL", "D", days, "W", "2026-10-05 00:00", "2026-10-10 00:00", "0000-0000:23456", NY),
                new("AAPL", "D", days, "W", "2026-10-05 09:00", "2026-10-09 16:00", "0900-1000,1500-1600:23456", NY),
                new("AAPL", "D", days, "W", "2026-10-04 17:00", "2026-10-09 17:00", "1700-1700:23456", NY),
                new("AAPL", "D", "2026-10-01 09:30;" + days, "M", "2026-10-01 09:30", "2026-10-30 09:45", "0930-0945:23456", NY),
                new("AAPL", "D", "2026-10-01 09:30;" + days, "M", "2026-09-30 17:00", "2026-10-30 17:00", "1700-1700:23456", NY),
                new("AAPL", "60", hours, "W", "2026-10-04 17:00", "2026-10-11 17:00", "1700-1700:23456", NY),
                new("AAPL", "60", hours, "W", "2026-10-05 09:30", "2026-10-12 09:30", "0930-0945:23456", NY),
                new("AAPL", "60", "2026-10-01 09:30;" + hours, "M", "2026-10-01 09:30", "2026-11-02 09:30", "0930-0945:23456", NY),
                new("BTCUSDT", "M", "2026-10-01 00:00", "D", "na", "na", "0930-0945", "UTC"),
                new("BTCUSDT", "M", "2026-10-01 00:00", "W", "-", "2026-10-04 09:45", "0930-0945", "UTC"),
                new("EURUSD", "D", "2025-11-20 17:00", "W", "2025-11-17 00:00", "2025-11-23 23:59", "0000-2359"),
                new("EURUSD", "D", "2025-11-20 17:00", "M", "-", "2025-11-30 23:59", "0000-2359"),
                new("EURUSD", "W", "2025-11-16 17:00", "W", "-", "2025-11-16 23:59", "0000-2359"),
                new("EURUSD", "60", "2025-11-21 16:00", "W", "-", "2025-11-24 00:00", "0000-2359"),
                new("EURUSD", "60", "2025-11-21 16:00", "M", "-", "2025-12-01 00:00", "0000-2359"));

            Block("time: offsets by weeks and months of a session",
                new("AAPL", "60", "2026-09-28 09:30;" + hours, "W", "2026-09-28 09:30", "-", "0930-1600:23456", NY, Steps: 1),
                new("AAPL", "60", hours, "W", "-", "2026-10-19 09:30", "0930-1600:23456", NY, Steps: -1),
                new("AAPL", "60", "2026-09-28 09:30;" + hours, "W", "2026-09-28 09:30", "-", "0930-0945:23456", NY, Steps: 2),
                new("AAPL", "60", hours, "W", "-", "2026-11-02 09:30", "0930-0945:23456", NY, Steps: -2),
                new("AAPL", "60", "2026-09-28 09:30;" + hours, "W", "2026-09-28 00:00", "-", "24x7", NY, Steps: 1),
                new("AAPL", "60", hours, "W", "-", "2026-10-19 00:00", "24x7", NY, Steps: -1),
                new("AAPL", "60", "2026-09-01 09:30;2026-10-01 09:30;" + hours, "M", "2026-09-01 09:30", "-", "0930-1600:23456", NY, Steps: 1),
                new("AAPL", "60", hours, "M", "-", "2026-12-01 09:30", "0930-1600:23456", NY, Steps: -1),
                new("AAPL", "60", hours, "W", "2026-10-05 09:30", "-", "0930-0945:23456", NY, Steps: 1),
                new("AAPL", "60", hours, "W", "-", "2026-10-26 09:30", "0930-0945:23456", NY, Steps: -1),
                new("AAPL", "D", "2026-09-28 09:30;" + days, "W", "2026-09-28 09:30", "-", "0930-0945:23456", NY, Steps: 1),
                new("AAPL", "D", days, "W", "-", "2026-10-16 09:45", "0930-0945:23456", NY, Steps: -1),
                new("EURUSD", "D", "2025-11-20 17:00", "W", "-", "2025-11-14 17:00", "", Steps: 1));

            Block("time: a session belongs to the day of its last minute",
                new("BTCUSDT", "60", "2025-06-15 17:00", "60", "2025-06-15 17:00", "2025-06-15 18:00", "1700-0200:23456"),
                new("BTCUSDT", "60", "2025-06-13 17:00", "60", "na", "na", "1700-0200:23456"),
                new("BTCUSDT", "60", "2025-06-13 01:00", "60", "2025-06-13 01:00", "2025-06-13 02:00", "1700-0200:23456"),
                new("BTCUSDT", "30", "2025-01-15 12:00", "W", "2025-01-12 17:00", "2025-01-19 17:00", "1700-0200:23456"),
                new("BTCUSDT", "30", "2025-01-15 12:00", "M", "2024-12-31 17:00", "2025-02-02 17:00", "1700-0200:23456"),
                new("BTCUSDT", "30", "2025-01-15 12:00", "W", "2025-01-13 00:00", "2025-01-20 00:00", "0000-0000:23456"),
                new("BTCUSDT", "30", "2025-01-15 12:00", "M", "2025-01-01 00:00", "2025-02-03 00:00", "0000-0000:23456"),
                new("BTCUSDT", "30", "2025-01-15 12:00", "M", "2025-01-01 00:00", "2025-02-01 00:00", "0000-0000"));

            Block("time: a session in the nights the clocks change",
                new("BTCUSDT", "30", "2025-03-09 03:00", "D", "2025-03-09 00:00Z", "2025-03-09 08:00Z", "1900-0400", NY),
                new("BTCUSDT", "30", "2025-03-09 07:30", "D", "2025-03-09 06:00Z", "2025-03-09 09:00Z", "0100-0500", NY),
                new("BTCUSDT", "30", "2025-11-02 03:00", "D", "2025-11-01 23:00Z", "2025-11-02 09:00Z", "1900-0400", NY),
                new("BTCUSDT", "30", "2025-11-02 07:30", "D", "2025-11-02 05:00Z", "2025-11-02 10:00Z", "0100-0500", NY),
                new("BTCUSDT", "30", "2025-03-09 03:00", "D", "2025-03-08 22:00Z", "2025-03-09 07:00Z", "1700-0200", NY),
                new("BTCUSDT", "30", "2025-11-02 03:00", "D", "2025-11-01 21:00Z", "2025-11-02 06:00Z", "1700-0200", NY),
                new("BTCUSDT", "30", "2025-03-08 21:00", "30", "2025-03-08 21:00Z", "2025-03-08 21:30Z", "1700-0200", NY),
                new("BTCUSDT", "30", "2025-03-09 06:00", "30", "na", "na", "1700-0200", NY),
                new("BTCUSDT", "30", "2025-11-01 21:00", "30", "na", "na", "1700-0200", NY),
                new("BTCUSDT", "30", "2025-11-02 06:30", "30", "2025-11-02 06:30Z", "2025-11-02 07:00Z", "1700-0200", NY),
                new("BTCUSDT", "30", "2025-03-09 06:00", "30", "2025-03-09 06:00Z", "2025-03-09 06:30Z", "2200-0230", NY),
                new("BTCUSDT", "30", "2025-03-09 06:30", "30", "na", "na", "2200-0230", NY),
                new("BTCUSDT", "30", "2025-03-09 06:30", "30", "na", "na", "0130-0230", NY),
                new("BTCUSDT", "30", "2025-11-02 05:00", "30", "na", "na", "1800-0100", NY),
                new("BTCUSDT", "30", "2025-03-29 19:00", "30", "2025-03-29 19:00Z", "2025-03-29 19:30Z", "2000-0100", "Europe/London"),
                new("BTCUSDT", "30", "2025-03-30 00:00", "30", "na", "na", "2000-0100", "Europe/London"),
                new("BTCUSDT", "30", "2025-10-25 16:30", "30", "na", "na", "1700-0200", "Europe/London"),
                new("BTCUSDT", "30", "2025-10-26 01:30", "30", "2025-10-26 01:30Z", "2025-10-26 02:00Z", "1700-0200", "Europe/London"),
                new("BTCUSDT", "D", "2026-03-08 00:00", "1", "2026-03-07 22:00", "2026-03-08 21:00", "1700-1700", NY),
                new("BTCUSDT", "D", "2025-11-02 00:00", "1", "2025-11-01 21:00", "2025-11-02 22:00", "1700-1700", NY));

            Block("time: the symbol's own session, also in another time zone",
                new("EURUSD", "D", "2025-11-20 17:00", "W", "2025-11-16 17:00", "2025-11-21 17:00", ""),
                new("AAPL.CFD", "10", "2026-09-22 09:30", "60", "2026-09-22 09:30", "2026-09-22 10:30", "invalid"),
                new("AAPL.CFD", "10", "2026-09-22 11:50", "60", "2026-09-22 15:30Z", "2026-09-22 16:00Z", "", "UTC"),
                new("AAPL.CFD", "10", "2026-09-22 13:00", "60", "na", "na", "regular", "UTC"),
                new("AAPL.CFD", "10", "2026-09-22 09:30", "60", "2026-09-22 09:00", "2026-09-22 10:00", "0000-0000"),
                new("BTCUSD", "10", "2026-09-21 19:20", "60", "2026-09-21 23:00Z", "2026-09-22 00:00Z", "", "UTC"),
                new("BTCUSD", "10", "2026-09-21 19:20", "60", "-", "2026-09-21 23:59Z", "0000-2359", "UTC"),
                new("BTCUSD", "10", "2026-09-21 10:10", "60", "2026-09-21 09:30", "2026-09-21 10:30", "0930-1600"),
                new("BTCUSD", "10", "2026-09-21 06:10", "60", "na", "na", "0930-1600"));

            bool Refuses(string symbol, string chart, string bars, string tf, string? session = null, int steps = 0)
            {
                try
                {
                    Call(Chart(symbol, chart, bars), new Case(symbol, chart, bars, tf, "", "", session, null, 0, steps), P.time);
                    return false;
                }
                catch (PineNotSupportedException)
                {
                    return true;
                }
            }
            check("time: refused where TradingView's answer is not measured (a holiday to step over, 2D of a session)",
                Refuses("AAPL", "60", mlk, "D", steps: 2) && !Refuses("AAPL", "60", mlk, "60", steps: 1)
                && Refuses("AAPL", "60", hours, "2D") && Refuses("BTCUSDT", "30", "2025-06-10 12:00", "2D", "0930-1600"));
            bool likeCapital = Refuses("INDEX.CFD", "60", mlk, "2D");
            foreach (string tf in new[] { "2D", "3D", "W", "M" })
                foreach (int steps in new[] { 0, 1, 2 })
                {
                    var c = new Case("", "60", mlk, tf, "", "", null, null, 0, steps);
                    likeCapital &= Call(Chart("INDEX.CFD, no holidays", "60", mlk), c, P.time) == Call(Chart("GOLD", "60", mlk), c, P.time);
                }
            check("time: a feed whose sidecar says it knows no holidays counts its days like CAPITALCOM's", likeCapital);
            bool Halts(string tf, string? session = null, int back = 0)
            {
                try
                {
                    Call(Chart("EURUSD", "60", "2025-11-21 16:00"), new Case("EURUSD", "60", "", tf, "", "", session, null, back), P.time);
                    return false;
                }
                catch (PineRuntimeException)
                {
                    return true;
                }
            }
            check("time: halts on a timeframe that is none, a malformed session and an offset out of range",
                Halts("invalid") && Halts("60", "0930-160") && Halts("60", "0930-1600:8") && Halts("60", back: -501) && Halts("60", back: 5001));

            // An hourly chart over two years answers every bar as a chart of that bar alone does: what a call keeps from one
            // bar to the next changes nothing.
            var year = new List<string>();
            for (var t = new DateTime(2025, 1, 1); t < new DateTime(2026, 12, 1); t = t.AddHours(1))
                year.Add(t.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture));
            bool same = true;
            foreach (var (tf, session, steps) in new[] { ("240", (string?)null, 0), ("D", null, 0), ("W", null, 0), ("3M", null, 0), ("60", "1700-0200:23456", 0),
                ("D", "0900-1000,1500-1600", 0), ("W", "0930-1600:23456", 0), ("60", "0930-1600", 3), ("M", "1700-0200:23456", 1) })
            {
                string? zone = session is null ? null : NY;
                var whole = Chart("BTCUSDT", "60", string.Join(";", year));
                CallState open = new(), close = new();
                for (int i = 0; i < year.Count && same; i++)
                {
                    whole.Bar = i;
                    double a = P.time(whole, open, tf, session!, zone!, 0, steps), b = P.time_close(whole, close, tf, session!, zone!, 0, steps);
                    if (i % 7 != 3)
                        continue;
                    var one = Chart("BTCUSDT", "60", year[i]);
                    double a1 = P.time(one, new CallState(), tf, session!, zone!, 0, steps), b1 = P.time_close(one, new CallState(), tf, session!, zone!, 0, steps);
                    if (a.Equals(a1) && b.Equals(b1))
                        continue;
                    same = false;
                    Console.WriteLine($"  {year[i]} {tf} {session} {steps}: {Text(whole, a)} / {Text(whole, b)}, alone {Text(one, a1)} / {Text(one, b1)}");
                }
            }
            check("time: every bar of two years as on its own", same);
        }

        private delegate double Function(PineContext c, CallState state, string timeframe, string session, string timezone, double back, double steps);

        private static string Call(PineContext chart, Case c, Function function) =>
            Text(chart, function(chart, new CallState(), c.Timeframe, c.Session!, c.Zone!, c.Back, c.Steps));

        private static string Text(PineContext c, double time) =>
            double.IsNaN(time) ? "na" : c.Local(time).ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture) + " = " + Utc(time);

        private static string Utc(double time) => DateTime.UnixEpoch.AddMilliseconds(time).ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture) + "Z";

        private static bool Same(PineContext c, string expected, string got)
        {
            if (expected == "na" || got == "na")
                return expected == got;
            var parts = got.Split(" = ");
            return expected.EndsWith('Z') ? parts[1] == expected[..^1] + ":00Z" : parts[0] == expected || parts[0] == expected + ":00";
        }

        private static PineContext Chart(string symbol, string timeframe, string bars)
        {
            var s = symbol switch
            {
                "EURUSD" => new PineSymbol { Prefix = "CAPITALCOM", Ticker = "EURUSD", Type = "forex", Timezone = NY, SessionHours = "1700-1700" },
                "BTCUSD" => new PineSymbol { Prefix = "CAPITALCOM", Ticker = "BTCUSD", Type = "crypto", Timezone = NY, SessionHours = "1700-1700" },
                "GOLD" => new PineSymbol { Prefix = "CAPITALCOM", Ticker = "GOLD", Type = "commodity", Timezone = NY, SessionHours = "1800-1700" },
                "INDEX.CFD" => new PineSymbol { Prefix = "BROKER", Ticker = "INDEX", Type = "index", Timezone = NY, SessionHours = "1800-1700" },
                "INDEX.CFD, no holidays" => new PineSymbol { Prefix = "BROKER", Ticker = "INDEX", Type = "index", Timezone = NY, SessionHours = "1800-1700", Holidays = false },
                "AAPL.CFD" => new PineSymbol { Prefix = "CAPITALCOM", Ticker = "AAPL", Type = "stock", Timezone = NY, SessionHours = "0930-1600" },
                "AAPL" => new PineSymbol { Prefix = "NASDAQ", Ticker = "AAPL", Type = "stock", Timezone = NY, SessionHours = "0930-1600" },
                "BTCUSDT" => new PineSymbol { Prefix = "BINANCE", Ticker = "BTCUSDT", Type = "crypto", Timezone = "Etc/UTC", SessionHours = "24x7" },
                _ => throw new ArgumentException(symbol),
            };
            var opens = bars.Split(';', StringSplitOptions.RemoveEmptyEntries)
                .Select(t => DateTime.ParseExact(t, "yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture)).ToArray();
            var c = new PineContext(PineContext.FindZone(s.Timezone)) { Bars = PineBars.Create(opens.Length), Timeframe = PineTimeframe.Parse(timeframe), Symbol = s };
            foreach (var t in opens)
                c.Bars.Add(PineCalendar.ToUtcMs(c, t), 0, 1, 1, 1, 1, 1);
            PineCalendar.FillTimeClose(c);
            c.Bar = opens.Length - 1;
            return c;
        }
    }
}
