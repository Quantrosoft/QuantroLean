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
    /// MQL4/MQL5 built-in enumeration members, with MetaTrader's own numeric values (so a value used as a number
    /// matches). They are <c>const int</c>, not a C# enum: in MQL an enumeration is an int and mixes freely with int
    /// (assignment, comparison, arithmetic, a ternary that yields an int), which a C# enum forbids. The generated C#
    /// imports this class with <c>using static</c>, so an EA names a member unqualified (SYMBOL_BID, PERIOD_H1,
    /// ORDER_TYPE_BUY), the way MQL does; the enum TYPES (ENUM_TIMEFRAMES, ...) the emitter maps to <c>int</c>. Members
    /// are unique across all MQL enums, so the flat import never clashes. A starter subset, grown as the corpus needs.
    /// </summary>
    public static class MqlEnums
    {
        // ENUM_TIMEFRAMES - chart periods (the odd values are MetaTrader's own).
        public const int PERIOD_CURRENT = 0;
        public const int PERIOD_M1 = 1;
        public const int PERIOD_M2 = 2;
        public const int PERIOD_M3 = 3;
        public const int PERIOD_M4 = 4;
        public const int PERIOD_M5 = 5;
        public const int PERIOD_M6 = 6;
        public const int PERIOD_M10 = 10;
        public const int PERIOD_M12 = 12;
        public const int PERIOD_M15 = 15;
        public const int PERIOD_M20 = 20;
        public const int PERIOD_M30 = 30;
        public const int PERIOD_H1 = 16385;
        public const int PERIOD_H2 = 16386;
        public const int PERIOD_H3 = 16387;
        public const int PERIOD_H4 = 16388;
        public const int PERIOD_H6 = 16390;
        public const int PERIOD_H8 = 16392;
        public const int PERIOD_H12 = 16396;
        public const int PERIOD_D1 = 16408;
        public const int PERIOD_W1 = 32769;
        public const int PERIOD_MN1 = 49153;

        // ENUM_SYMBOL_INFO_DOUBLE - double properties of a symbol.
        public const int SYMBOL_BID = 1;
        public const int SYMBOL_BIDHIGH = 2;
        public const int SYMBOL_BIDLOW = 3;
        public const int SYMBOL_ASK = 4;
        public const int SYMBOL_ASKHIGH = 5;
        public const int SYMBOL_ASKLOW = 6;
        public const int SYMBOL_LAST = 7;
        public const int SYMBOL_POINT = 16;
        public const int SYMBOL_TRADE_TICK_VALUE = 26;
        public const int SYMBOL_TRADE_TICK_SIZE = 27;
        public const int SYMBOL_TRADE_CONTRACT_SIZE = 28;
        public const int SYMBOL_VOLUME_MIN = 34;
        public const int SYMBOL_VOLUME_MAX = 35;
        public const int SYMBOL_VOLUME_STEP = 36;

        // ENUM_SYMBOL_INFO_INTEGER - int/long properties of a symbol.
        public const int SYMBOL_DIGITS = 17;
        public const int SYMBOL_SPREAD = 18;
        public const int SYMBOL_TRADE_STOPS_LEVEL = 25;

        // ENUM_ORDER_TYPE - order types.
        public const int ORDER_TYPE_BUY = 0;
        public const int ORDER_TYPE_SELL = 1;
        public const int ORDER_TYPE_BUY_LIMIT = 2;
        public const int ORDER_TYPE_SELL_LIMIT = 3;
        public const int ORDER_TYPE_BUY_STOP = 4;
        public const int ORDER_TYPE_SELL_STOP = 5;
        public const int ORDER_TYPE_BUY_STOP_LIMIT = 6;
        public const int ORDER_TYPE_SELL_STOP_LIMIT = 7;
        public const int ORDER_TYPE_CLOSE_BY = 8;

        // ENUM_POSITION_TYPE - position direction.
        public const int POSITION_TYPE_BUY = 0;
        public const int POSITION_TYPE_SELL = 1;

        // ENUM_ACCOUNT_MARGIN_MODE - account margin calculation mode.
        public const int ACCOUNT_MARGIN_MODE_RETAIL_NETTING = 0;
        public const int ACCOUNT_MARGIN_MODE_EXCHANGE = 1;
        public const int ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2;

        // ENUM_MA_METHOD - moving-average smoothing method.
        public const int MODE_SMA = 0;
        public const int MODE_EMA = 1;
        public const int MODE_SMMA = 2;
        public const int MODE_LWMA = 3;

        // ENUM_APPLIED_PRICE - price used for an indicator.
        public const int PRICE_CLOSE = 1;
        public const int PRICE_OPEN = 2;
        public const int PRICE_HIGH = 3;
        public const int PRICE_LOW = 4;
        public const int PRICE_MEDIAN = 5;
        public const int PRICE_TYPICAL = 6;
        public const int PRICE_WEIGHTED = 7;

        // ENUM_POSITION_PROPERTY_INTEGER - int/long properties of a position.
        public const int POSITION_TICKET = 1;
        public const int POSITION_TIME = 2;
        public const int POSITION_TIME_MSC = 6;
        public const int POSITION_TIME_UPDATE = 7;
        public const int POSITION_TIME_UPDATE_MSC = 8;
        public const int POSITION_TYPE = 9;
        public const int POSITION_MAGIC = 12;
        public const int POSITION_IDENTIFIER = 13;
        public const int POSITION_REASON = 14;

        // ENUM_POSITION_PROPERTY_DOUBLE - double properties of a position.
        public const int POSITION_VOLUME = 8;
        public const int POSITION_PRICE_OPEN = 9;
        public const int POSITION_SL = 10;
        public const int POSITION_TP = 11;
        public const int POSITION_PRICE_CURRENT = 12;
        public const int POSITION_SWAP = 13;
        public const int POSITION_PROFIT = 14;

        // ENUM_POSITION_PROPERTY_STRING - string properties of a position.
        public const int POSITION_SYMBOL = 26;
        public const int POSITION_COMMENT = 27;
        public const int POSITION_EXTERNAL_ID = 28;

        // Indicator line identifiers (iMACD/iStochastic main & signal, iBands/iEnvelopes/iADX upper & lower lines).
        public const int MAIN_LINE = 0;
        public const int SIGNAL_LINE = 1;
        public const int UPPER_LINE = 1;
        public const int LOWER_LINE = 2;
        public const int UPPER_HISTOGRAM = 1;
        public const int LOWER_HISTOGRAM = 2;
        public const int MODE_MAIN = 0;
        public const int MODE_SIGNAL = 1;
        public const int MODE_PLUSDI = 1;
        public const int MODE_MINUSDI = 2;

        // ENUM_APPLIED_VOLUME - which volume an indicator uses.
        public const int VOLUME_TICK = 0;
        public const int VOLUME_REAL = 1;

        // ENUM_STO_PRICE - the price base of the Stochastic oscillator.
        public const int STO_LOWHIGH = 0;
        public const int STO_CLOSECLOSE = 1;

        // ENUM_LOG_LEVELS - the standard-library trade classes' logging level.
        public const int LOG_LEVEL_NONE = 0;
        public const int LOG_LEVEL_ERRORS = 1;
        public const int LOG_LEVEL_ALL = 2;

        // ENUM_DEAL_PROPERTY_STRING - string properties of a deal.
        public const int DEAL_SYMBOL = 16;
        public const int DEAL_COMMENT = 17;
        public const int DEAL_EXTERNAL_ID = 20;

        // ENUM_DEAL_PROPERTY_INTEGER - int/long properties of a deal.
        public const int DEAL_TICKET = 1;
        public const int DEAL_ORDER = 2;
        public const int DEAL_TIME = 3;
        public const int DEAL_TIME_MSC = 4;
        public const int DEAL_TYPE = 5;
        public const int DEAL_ENTRY = 6;
        public const int DEAL_MAGIC = 7;
        public const int DEAL_REASON = 8;
        public const int DEAL_POSITION_ID = 9;

        // ENUM_DEAL_PROPERTY_DOUBLE - double properties of a deal.
        public const int DEAL_VOLUME = 10;
        public const int DEAL_PRICE = 11;
        public const int DEAL_COMMISSION = 12;
        public const int DEAL_SWAP = 13;
        public const int DEAL_PROFIT = 14;
        public const int DEAL_FEE = 15;

        // ENUM_ACCOUNT_INFO_DOUBLE - double properties of the account.
        public const int ACCOUNT_BALANCE = 0;
        public const int ACCOUNT_CREDIT = 1;
        public const int ACCOUNT_PROFIT = 2;
        public const int ACCOUNT_EQUITY = 3;
        public const int ACCOUNT_MARGIN = 4;
        public const int ACCOUNT_MARGIN_FREE = 5;
        public const int ACCOUNT_MARGIN_LEVEL = 6;

        // ENUM_ACCOUNT_INFO_INTEGER - int/long properties of the account.
        public const int ACCOUNT_LOGIN = 0;
        public const int ACCOUNT_TRADE_MODE = 32;
        public const int ACCOUNT_LEVERAGE = 35;
        public const int ACCOUNT_MARGIN_MODE = 43;
        public const int ACCOUNT_CURRENCY_DIGITS = 44;

        // ENUM_TERMINAL_INFO_INTEGER - int/long properties of the terminal.
        public const int TERMINAL_BUILD = 2;
        public const int TERMINAL_CONNECTED = 6;
        public const int TERMINAL_TRADE_ALLOWED = 11;
        public const int TERMINAL_EXPERT_ENABLED = 13;
    }
}
