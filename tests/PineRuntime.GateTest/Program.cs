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
    /// The broker emulator's big-money sizing gate (StrategyEngine.GateEntryLots and its money in ticks) against the
    /// sizing events PyneSys measured on TradingView with BINANCE:BTCUSDT 30m (tick 0.01, lot 1e-5), cited by PyneCore
    /// as its regression test test_123_big_money_sizing_quantized: the budgets come from TradingView's full-precision
    /// strategy.equity plot of the published scripts "Fractal Breakout Strategy [KL]" (5 % of a 1e9 account) and
    /// "Hybrid: RSI + Breakout + Dashboard" (100 % of the equity), the lot counts from TradingView's trade lists.
    /// Exit code 0 = every case as measured.
    /// </summary>
    internal static class Program
    {
        private const double Tick = 0.01, LotsPerContract = 100000.0;
        private static int _failed;

        private static int Main()
        {
            // Fractal Breakout: the raw quotient floors one lot short of what TradingView sized; the budget on
            // 10 significant digits gives TradingView's lot count.
            foreach (var (bar, money, unit, lots) in new[]
            {
                ("2025-03-11 05:30", 50339185.945264585, 80261.78, 62718751.0),
                ("2026-01-31 08:00", 49966033.61529095, 83097.99, 60129052.0),
                ("2026-03-29 10:00", 49869517.34895752, 66468.21, 75027622.0),
            })
            {
                Check($"Fractal Breakout {bar}: the raw budget floors one lot short", Math.Floor(money / unit * LotsPerContract) == lots - 1);
                Check($"Fractal Breakout {bar}: the budget on 10 digits floors to {lots} lots", Math.Floor(StrategyEngine.Sig10(money) / unit * LotsPerContract) == lots);
            }

            // Fractal Breakout 2026-08-25 18:30: the raw budget lies 0.05 tick under the cost's grid ceiling on an even
            // multiple, which the gate rejects; the budget on 10 digits lies on it, and TradingView fills 632.93356.
            {
                double money = 50082766.739484586, unit = 79128.0, lots = 63293356;
                Check("Fractal Breakout 2026-08-25 18:30: floored size", Math.Floor(StrategyEngine.Sig10(money) / unit * LotsPerContract) == lots);
                Check("Fractal Breakout 2026-08-25 18:30: the gate rejects the raw budget", double.IsNaN(StrategyEngine.GateEntryLots(money / Tick, lots, LotsPerContract, unit, Tick, unit)));
                Check("Fractal Breakout 2026-08-25 18:30: the gate fills the quantized budget", StrategyEngine.GateEntryLots(StrategyEngine.MoneyTicks(money, Tick), lots, LotsPerContract, unit, Tick, unit) == lots);
            }

            // Hybrid 2026-01-29 15:30: the budget reaches the next lot's grid threshold, the gate is judged one lot
            // larger, and its odd-multiple branch hands back the floored size (1212.66322 contracts on TradingView).
            {
                double money = 102996363.0495567, unit = 84934.02;
                double lots = Math.Floor(StrategyEngine.Sig10(money) / unit * LotsPerContract);
                Check("Hybrid 2026-01-29 15:30: floored size", lots == 121266322);
                Check("Hybrid 2026-01-29 15:30: the bumped gate trims back to the floored size", StrategyEngine.GateEntryLots(StrategyEngine.MoneyTicks(money, Tick), lots + 1, LotsPerContract, unit, Tick, unit) == lots);
            }

            // Hybrid 2026-05-14 14:30: at 100 % the budget rounded up buys more than the account holds; the sizing gate
            // on the quantized budget grants it, the margin check at placement on the raw equity refuses to open it
            // (TradingView closes the reversed short at the next open and leaves the long unopened).
            {
                double equity = 468246869.3555109, price = 80964.85;
                double lots = Math.Floor(StrategyEngine.Sig10(equity) / price * LotsPerContract);
                Check("Hybrid 2026-05-14 14:30: floored size", lots == 578333523);
                Check("Hybrid 2026-05-14 14:30: the sizing gate grants it", StrategyEngine.GateEntryLots(StrategyEngine.MoneyTicks(equity, Tick), lots, LotsPerContract, price, Tick, price) == lots);
                Check("Hybrid 2026-05-14 14:30: the margin check on the raw equity refuses it", double.IsNaN(StrategyEngine.GateEntryLots(equity / Tick, lots, LotsPerContract, price, Tick, price)));
            }

            OvernightDays.Run(Check);
            ClosedTrail.Run(Check);
            LiveRequests.Run(Check);
            Stops.Run(Check);
            Fills.Run(Check);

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
