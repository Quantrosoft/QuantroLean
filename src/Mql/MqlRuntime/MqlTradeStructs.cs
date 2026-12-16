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
    // The MQL5 low-level trading structures, with their fields in MQL's integer mapping (ulong/datetime -> long,
    // uint -> int, the ENUM_ fields -> int). They are plain public fields because MQL code reads and writes them
    // directly (request.action = ..., result.retcode). Default-constructed, every field is zero as MQL expects.

    /// <summary>MqlTradeRequest: the structure an EA fills and passes to OrderSend/OrderCheck.</summary>
    public struct MqlTradeRequest
    {
        public int action;          // ENUM_TRADE_REQUEST_ACTIONS
        public long magic;          // ulong
        public long order;          // ulong ticket
        public string symbol;
        public double volume;
        public double price;
        public double stoplimit;
        public double sl;
        public double tp;
        public long deviation;      // ulong points
        public int type;            // ENUM_ORDER_TYPE
        public int type_filling;    // ENUM_ORDER_TYPE_FILLING
        public int type_time;       // ENUM_ORDER_TYPE_TIME
        public long expiration;     // datetime
        public string comment;
        public long position;       // ulong ticket
        public long position_by;    // ulong ticket
    }

    /// <summary>MqlTradeResult: OrderSend's reply.</summary>
    public struct MqlTradeResult
    {
        public int retcode;         // uint
        public long deal;           // ulong
        public long order;          // ulong
        public double volume;
        public double price;
        public double bid;
        public double ask;
        public string comment;
        public int request_id;      // uint
        public int retcode_external;
    }

    /// <summary>MqlTradeCheckResult: OrderCheck's reply.</summary>
    public struct MqlTradeCheckResult
    {
        public int retcode;         // uint
        public double balance;
        public double equity;
        public double profit;
        public double margin;
        public double margin_free;
        public double margin_level;
        public string comment;
    }

    /// <summary>MqlTradeTransaction: the OnTradeTransaction event payload.</summary>
    public struct MqlTradeTransaction
    {
        public long deal;           // ulong
        public long order;          // ulong
        public string symbol;
        public int type;            // ENUM_TRADE_TRANSACTION_TYPE
        public int order_type;      // ENUM_ORDER_TYPE
        public int order_state;     // ENUM_ORDER_STATE
        public int deal_type;       // ENUM_DEAL_TYPE
        public int time_type;       // ENUM_ORDER_TYPE_TIME
        public long time_expiration;// datetime
        public double price;
        public double price_trigger;
        public double price_sl;
        public double price_tp;
        public double volume;
        public long position;       // ulong
        public long position_by;    // ulong
    }
}
