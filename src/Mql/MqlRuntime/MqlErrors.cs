// MIT License. Copyright (c) Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// MetaTrader's ERR_* run-time error codes (the values GetLastError returns), imported with <c>using static</c>
    /// into generated EAs. GetLastError is NOT-WIRED (the environment owns the last error), so these matter only when
    /// an EA compares its result against a named code; the values follow the MQL5 documentation.
    /// </summary>
    public static class MqlErrors
    {
        public const int ERR_SUCCESS = 0;
        public const int ERR_NO_ERROR = 0;
        // Runtime.
        public const int ERR_INTERNAL_ERROR = 4001;
        public const int ERR_WRONG_INTERNAL_PARAMETER = 4002;
        public const int ERR_INVALID_PARAMETER = 4003;
        public const int ERR_NOT_ENOUGH_MEMORY = 4004;
        public const int ERR_STRUCT_WITHOBJECTS_ORCLASS = 4005;
        public const int ERR_INVALID_ARRAY = 4006;
        public const int ERR_ARRAY_RESIZE_ERROR = 4007;
        public const int ERR_STRING_RESIZE_ERROR = 4008;
        public const int ERR_NOTINITIALIZED_STRING = 4009;
        public const int ERR_INVALID_DATETIME = 4010;
        public const int ERR_ARRAY_BAD_SIZE = 4011;
        public const int ERR_INVALID_POINTER = 4012;
        public const int ERR_ZERODIVIDE = 4013;
        public const int ERR_UNKNOWN_COMMAND = 4014;
        public const int ERR_WRONG_STRING_DATE = 4015;
        public const int ERR_TOO_LONG_STRING = 4016;
        public const int ERR_FUNCTION_NOT_ALLOWED = 4017;
        public const int ERR_RESOURCE_NOT_FOUND = 4018;
        public const int ERR_RESOURCE_UNSUPPORTED_TYPE = 4019;
        public const int ERR_RESOURCE_NAME_DUPLICATED = 4020;
        public const int ERR_MQL5_WRONG_PROPERTY = 4051;
        public const int ERR_CHAR_ARRAY_RESIZE_ERROR = 4056;
        // Charts.
        public const int ERR_CHART_WRONG_ID = 4101;
        public const int ERR_CHART_NO_REPLY = 4102;
        public const int ERR_CHART_NOT_FOUND = 4103;
        public const int ERR_CHART_NO_EXPERT = 4104;
        public const int ERR_CHART_CANNOT_OPEN = 4105;
        public const int ERR_CHART_CANNOT_CHANGE = 4106;
        public const int ERR_CHART_WRONG_PARAMETER = 4107;
        public const int ERR_CHART_CANNOT_CREATE_TIMER = 4108;
        public const int ERR_CHART_WRONG_PROPERTY = 4109;
        // Graphical objects.
        public const int ERR_OBJECT_ERROR = 4201;
        public const int ERR_OBJECT_NOT_FOUND = 4202;
        public const int ERR_OBJECT_WRONG_PROPERTY = 4203;
        public const int ERR_OBJECT_GETDATE_FAILED = 4204;
        public const int ERR_OBJECT_GETVALUE_FAILED = 4205;
        // MarketInfo.
        public const int ERR_MARKET_UNKNOWN_SYMBOL = 4301;
        public const int ERR_MARKET_NOT_SELECTED = 4302;
        public const int ERR_MARKET_WRONG_PROPERTY = 4303;
        public const int ERR_MARKET_LASTTIME_UNKNOWN = 4304;
        public const int ERR_MARKET_NOT_ALLOWED = 4305;
        // History.
        public const int ERR_HISTORY_NOT_FOUND = 4401;
        public const int ERR_HISTORY_WRONG_PROPERTY = 4402;
        public const int ERR_HISTORY_TIMEOUT = 4403;
        public const int ERR_HISTORY_BARS_LIMIT = 4404;
        public const int ERR_HISTORY_LOAD_ERRORS = 4405;
        public const int ERR_HISTORY_SMALL_BUFFER = 4407;
        // Global variables.
        public const int ERR_GLOBALVARIABLE_NOT_FOUND = 4501;
        public const int ERR_GLOBALVARIABLE_EXISTS = 4502;
        public const int ERR_GLOBALVARIABLE_NOT_MODIFIED = 4503;
        public const int ERR_GLOBALVARIABLE_CANNOTREAD = 4504;
        public const int ERR_GLOBALVARIABLE_CANNOTWRITE = 4505;
        // Custom indicator.
        public const int ERR_CUSTOM_WRONG_PROPERTY = 4601;
        // Account.
        public const int ERR_ACCOUNT_WRONG_PROPERTY = 4701;
        public const int ERR_TRADE_WRONG_PROPERTY = 4751;
        public const int ERR_TRADE_DISABLED = 4752;
        public const int ERR_TRADE_POSITION_NOT_FOUND = 4753;
        public const int ERR_TRADE_ORDER_NOT_FOUND = 4754;
        public const int ERR_TRADE_DEAL_NOT_FOUND = 4755;
        public const int ERR_TRADE_SEND_FAILED = 4756;
        public const int ERR_TRADE_CALC_FAILED = 4757;
        // Indicator creation.
        public const int ERR_INDICATOR_UNKNOWN_SYMBOL = 4801;
        public const int ERR_INDICATOR_CANNOT_CREATE = 4802;
        public const int ERR_INDICATOR_NO_MEMORY = 4803;
        public const int ERR_INDICATOR_CANNOT_APPLY = 4804;
        public const int ERR_INDICATOR_CANNOT_ADD = 4805;
        public const int ERR_INDICATOR_DATA_NOT_FOUND = 4806;
        public const int ERR_INDICATOR_WRONG_HANDLE = 4807;
        public const int ERR_INDICATOR_WRONG_PARAMETERS = 4808;
        public const int ERR_INDICATOR_PARAMETERS_MISSING = 4809;
        // File.
        public const int ERR_FILE_CANNOT_OPEN = 5002;
        public const int ERR_TOO_MANY_FILES = 5003;
        public const int ERR_WRONG_FILENAME = 5004;
        public const int ERR_TOO_LONG_FILENAME = 5005;
        public const int ERR_CANNOT_DELETE_FILE = 5006;
        public const int ERR_INVALID_FILEHANDLE = 5007;
        public const int ERR_WRONG_FILEHANDLE = 5008;
        public const int ERR_FILE_NOTTOWRITE = 5009;
        public const int ERR_FILE_NOTTOREAD = 5010;
        public const int ERR_FILE_NOTBIN = 5011;
        public const int ERR_FILE_NOTTXT = 5012;
        public const int ERR_FILE_NOTTXTORCSV = 5013;
        public const int ERR_FILE_NOTCSV = 5014;
        public const int ERR_FILE_READERROR = 5015;
        public const int ERR_FILE_WRITEERROR = 5016;
        public const int ERR_FILE_BINSTRINGSIZE = 5017;
        public const int ERR_FILE_ISNOTEXIST = 5019;
        public const int ERR_FILE_ISEXIST = 5020;
    }
}
