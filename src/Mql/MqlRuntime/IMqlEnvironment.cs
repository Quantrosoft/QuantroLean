/* MIT License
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

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// The world an EA runs in: the chart symbol and period, the current server time, the market quote and logging.
    /// A host implements it - the Lean host (on tick data) for a real backtest, and a simple in-memory host for the
    /// run test. Every <see cref="MqlProgram"/> built-in that touches the market or writes output goes through here, so
    /// the emitted EA code never talks to Lean directly. It grows as the corpus needs more built-ins.
    /// </summary>
    public interface IMqlEnvironment
    {
        string Symbol { get; }
        ENUM_TIMEFRAMES Period { get; }

        /// <summary>Current server time as a MetaTrader datetime (seconds since 1970-01-01 UTC).</summary>
        long TimeCurrent();

        double SymbolInfoDouble(string symbol, ENUM_SYMBOL_INFO_DOUBLE property);
        long SymbolInfoInteger(string symbol, ENUM_SYMBOL_INFO_INTEGER property);

        void Print(string message);
        void Comment(string message);
    }
}
