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
        private bool _asyncMode;
        // The result of the last trade operation. NOT-WIRED: filled with a success code until the broker emulator
        // reports a real one; the Result* accessors read it.
        private MqlTradeResult _result;

        public void SetExpertMagicNumber(long magic) => _magic = magic;
        public void SetDeviationInPoints(long deviation) => _deviation = deviation;
        public void SetMarginMode() { /* reads the account margin mode; no state needed yet */ }
        public bool SetTypeFillingBySymbol(string symbol) { _typeFilling = 0; return true; }
        public void SetTypeFilling(int filling) => _typeFilling = filling;
        public void SetAsyncMode(bool async) => _asyncMode = async;
        public void SetTypeTime(int type) { }
        // Some EAs call these setters on a CTrade subclass; keep them so the base compiles (NOT-WIRED).
        public bool SetStopLossPrice(double price) => true;
        public bool SetTakeProfitPrice(double price) => true;
        public long RequestMagic() => _magic;

        // ---- Result accessors (read the last operation's MqlTradeResult) ----------------------------------------
        public int ResultRetcode() => _result.retcode;
        public string ResultRetcodeDescription() => _result.retcode == MqlEnums.TRADE_RETCODE_DONE ? "Done" : _result.retcode.ToString();
        public int ResultCode() => _result.retcode;
        public int CheckResultRetcode() => _result.retcode;
        public string CheckResultRetcodeDescription() => ResultRetcodeDescription();
        public long ResultDeal() => _result.deal;
        public long ResultOrder() => _result.order;
        public double ResultVolume() => _result.volume;
        public double ResultPrice() => _result.price;
        public double ResultBid() => _result.bid;
        public double ResultAsk() => _result.ask;
        public string ResultOrderString() => _result.comment;

        // orderType is an MQL enum, i.e. an int; magic and deviation are MQL ulong handles carried as long.
        /// <summary>Opens a position. Forwards to the broker emulator when present.</summary>
        public bool PositionOpen(string symbol, int orderType, double volume, double price,
            double sl, double tp, string comment = "")
        {
            var env = MqlRuntimeContext.Current;
            bool ok = env != null && env.PositionOpen(symbol, orderType, volume, price, sl, tp, _magic, comment);
            FillResult(ok, volume, price);
            return ok;
        }

        // NOT-WIRED: record a success code so the EA's Result* checks pass until the broker emulator fills a real one.
        private void FillResult(bool ok, double volume, double price)
        {
            _result = default;
            _result.retcode = ok ? MqlEnums.TRADE_RETCODE_DONE : MqlEnums.TRADE_RETCODE_ERROR;
            _result.volume = volume;
            _result.price = price;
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

        /// <summary>
        /// MQL5 CTrade::CheckVolume - the largest volume the free margin allows for this order, or the requested
        /// volume if it fits. NOT-WIRED margin model: the requested volume is returned unchanged.
        /// </summary>
        public double CheckVolume(string symbol, double volume, double price, int orderType) => volume;

        /// <summary>Changes the stop loss and take profit of the position with the given ticket (by-ticket overload).</summary>
        public bool PositionModify(long ticket, double sl, double tp)
        {
            var env = MqlRuntimeContext.Current;
            bool ok = env != null && env.PositionModifyByTicket(ticket, sl, tp);
            FillResult(ok, 0, 0);
            return ok;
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

        /// <summary>Closes part of the position's volume (MQL5's CTrade::PositionClosePartial).</summary>
        public bool PositionClosePartial(string symbol, double volume, long deviation = long.MaxValue)
        {
            var env = MqlRuntimeContext.Current;
            bool ok = env != null && env.PositionClose(symbol, deviation, _magic);
            FillResult(ok, volume, 0);
            return ok;
        }
        public bool PositionClosePartial(long ticket, double volume, long deviation = long.MaxValue)
        {
            var env = MqlRuntimeContext.Current;
            bool ok = env != null && env.PositionCloseByTicket(ticket, deviation);
            FillResult(ok, volume, 0);
            return ok;
        }

        // Pending orders. NOT-WIRED: recorded and reported as placed until the broker emulator carries them.
        public bool BuyLimit(double volume, double price, string symbol = null, double sl = 0, double tp = 0,
            int typeTime = 0, long expiration = 0, string comment = "") { FillResult(true, volume, price); return true; }
        public bool SellLimit(double volume, double price, string symbol = null, double sl = 0, double tp = 0,
            int typeTime = 0, long expiration = 0, string comment = "") { FillResult(true, volume, price); return true; }
        public bool BuyStop(double volume, double price, string symbol = null, double sl = 0, double tp = 0,
            int typeTime = 0, long expiration = 0, string comment = "") { FillResult(true, volume, price); return true; }
        public bool SellStop(double volume, double price, string symbol = null, double sl = 0, double tp = 0,
            int typeTime = 0, long expiration = 0, string comment = "") { FillResult(true, volume, price); return true; }

        public bool OrderDelete(long ticket) { FillResult(true, 0, 0); return true; }
        public bool OrderModify(long ticket, double price, double sl, double tp, int typeTime = 0,
            long expiration = 0, double stoplimit = 0) { FillResult(true, 0, price); return true; }
    }
}
