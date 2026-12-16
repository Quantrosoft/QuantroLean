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
    /// MQL5's standard-library trade class <c>CTrade</c> (from <c>Trade\Trade.mqh</c>). The EA's
    /// <c>#include &lt;Trade\Trade.mqh&gt;</c> is ignored by the compiler; this runtime type supplies the class, the way
    /// the Pine engine supplies the Pine built-ins. The trade operations forward to the broker through the ambient
    /// <see cref="MqlRuntimeContext"/>; until the broker emulator is wired in, the request is recorded and reported as
    /// accepted so an EA runs end to end without placing a real fill.
    /// </summary>
    public class CTrade
    {
        private long _magic;
        private long _deviation = 10;
        private int _typeFilling;

        public void SetExpertMagicNumber(long magic) => _magic = magic;
        public void SetDeviationInPoints(long deviation) => _deviation = deviation;
        public void SetMarginMode() { /* reads the account margin mode; no state needed yet */ }
        public bool SetTypeFillingBySymbol(string symbol) { _typeFilling = 0; return true; }
        public long RequestMagic() => _magic;

        // orderType is an MQL enum, i.e. an int; magic and deviation are MQL ulong handles carried as long.
        /// <summary>Opens a position. Forwards to the broker emulator when present.</summary>
        public bool PositionOpen(string symbol, int orderType, double volume, double price,
            double sl, double tp, string comment = "")
        {
            var env = MqlRuntimeContext.Current;
            return env != null && env.PositionOpen(symbol, orderType, volume, price, sl, tp, _magic, comment);
        }

        /// <summary>Closes the position on a symbol. Forwards to the broker emulator when present.</summary>
        public bool PositionClose(string symbol, long deviation = long.MaxValue)
        {
            var env = MqlRuntimeContext.Current;
            return env != null && env.PositionClose(symbol, deviation, _magic);
        }

        /// <summary>Closes the position with the given ticket (MQL5's by-ticket overload).</summary>
        public bool PositionClose(long ticket, long deviation = long.MaxValue)
        {
            var env = MqlRuntimeContext.Current;
            return env != null && env.PositionCloseByTicket(ticket, deviation);
        }

        /// <summary>Changes the stop loss and take profit of the open position on a symbol.</summary>
        public bool PositionModify(string symbol, double sl, double tp)
        {
            var env = MqlRuntimeContext.Current;
            return env != null && env.PositionModify(symbol, sl, tp, _magic);
        }

        /// <summary>The server comment of the last trade request. A stub until the emulator reports one.</summary>
        public string ResultComment() => _resultComment;
        private string _resultComment = "";

        /// <summary>Sets the logging level of the trade class (ENUM_LOG_LEVELS). Logging is a stub here.</summary>
        public void LogLevel(int level) => _logLevel = level;
        private int _logLevel;

        /// <summary>Prints the last trade request's result. A stub until the emulator reports one.</summary>
        public void PrintResult() { }

        public bool Buy(double volume, string symbol = null, double price = 0, double sl = 0, double tp = 0, string comment = "") =>
            PositionOpen(symbol, MqlEnums.ORDER_TYPE_BUY, volume, price, sl, tp, comment);
        public bool Sell(double volume, string symbol = null, double price = 0, double sl = 0, double tp = 0, string comment = "") =>
            PositionOpen(symbol, MqlEnums.ORDER_TYPE_SELL, volume, price, sl, tp, comment);
    }
}
