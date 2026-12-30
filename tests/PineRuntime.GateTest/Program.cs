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
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// The Pine runtime against what TradingView does where that has been measured, without its charts: the margin and
    /// sizing rules, the exits and fills, sessions and live requests. Exit code 0 = every case as measured.
    /// </summary>
    internal static class Program
    {
        private static int _failed;

        private static int Main()
        {
            MarginRules.Run(Check);
            OvernightDays.Run(Check);
            ClosedTrail.Run(Check);
            LiveRequests.Run(Check);
            Stops.Run(Check);
            History.Run(Check);
            Fills.Run(Check);
            Dates.Run(Check);
            Values.Run(Check);
            Language.Run(Check);
            Owners.Run(Check);
            Rules.Run(Check);
            Arguments.Run(Check);
            CalcBars.Run(Check);
            Requests.Run(Check);
            Windows.Run(Check);
            Sessions.Run(Check);

            Console.WriteLine(_failed == 0 ? "[GATETEST][END] all cases as measured" : $"[GATETEST][END] {_failed} case(s) FAILED");
            return _failed == 0 ? 0 : 1;
        }

        private static void Check(string what, bool ok)
        {
            Console.WriteLine((ok ? "ok      " : "FAILED  ") + what);
            if (!ok)
                _failed++;
        }
    }
}
