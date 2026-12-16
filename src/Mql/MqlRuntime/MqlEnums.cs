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

// MQL4/MQL5 built-in enumerations, with MetaTrader's own numeric values (so a value used as a number matches). The
// generated C# imports each with `using static`, so an EA can name a member unqualified (SYMBOL_BID, PERIOD_H1), the
// way MQL does. Members are unique across all MQL enums, so the imports never clash. This is a starter subset grown
// as the corpus needs more.

namespace QuantroLean.Mql.Runtime
{
    /// <summary>Chart periods (ENUM_TIMEFRAMES); the odd values are MetaTrader's own.</summary>
    public enum ENUM_TIMEFRAMES
    {
        PERIOD_CURRENT = 0,
        PERIOD_M1 = 1,
        PERIOD_M2 = 2,
        PERIOD_M3 = 3,
        PERIOD_M4 = 4,
        PERIOD_M5 = 5,
        PERIOD_M6 = 6,
        PERIOD_M10 = 10,
        PERIOD_M12 = 12,
        PERIOD_M15 = 15,
        PERIOD_M20 = 20,
        PERIOD_M30 = 30,
        PERIOD_H1 = 16385,
        PERIOD_H2 = 16386,
        PERIOD_H3 = 16387,
        PERIOD_H4 = 16388,
        PERIOD_H6 = 16390,
        PERIOD_H8 = 16392,
        PERIOD_H12 = 16396,
        PERIOD_D1 = 16408,
        PERIOD_W1 = 32769,
        PERIOD_MN1 = 49153,
    }

    /// <summary>double properties of a symbol (ENUM_SYMBOL_INFO_DOUBLE), MetaTrader's own values.</summary>
    public enum ENUM_SYMBOL_INFO_DOUBLE
    {
        SYMBOL_BID = 1,
        SYMBOL_BIDHIGH = 2,
        SYMBOL_BIDLOW = 3,
        SYMBOL_ASK = 4,
        SYMBOL_ASKHIGH = 5,
        SYMBOL_ASKLOW = 6,
        SYMBOL_LAST = 7,
        SYMBOL_POINT = 16,
        SYMBOL_TRADE_TICK_VALUE = 26,
        SYMBOL_TRADE_TICK_SIZE = 27,
        SYMBOL_TRADE_CONTRACT_SIZE = 28,
        SYMBOL_VOLUME_MIN = 34,
        SYMBOL_VOLUME_MAX = 35,
        SYMBOL_VOLUME_STEP = 36,
    }

    /// <summary>int/long properties of a symbol (ENUM_SYMBOL_INFO_INTEGER), a starter subset.</summary>
    public enum ENUM_SYMBOL_INFO_INTEGER
    {
        SYMBOL_DIGITS = 17,
        SYMBOL_SPREAD = 18,
        SYMBOL_TRADE_STOPS_LEVEL = 25,
    }
}
