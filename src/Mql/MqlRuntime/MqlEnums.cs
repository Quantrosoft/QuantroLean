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
        public const int SYMBOL_SELECT = 0;
        public const int SYMBOL_VISIBLE = 76;
        public const int SYMBOL_VOLUME = 10;
        public const int SYMBOL_VOLUMEHIGH = 11;
        public const int SYMBOL_VOLUMELOW = 12;
        public const int SYMBOL_TIME = 15;
        public const int SYMBOL_TIME_MSC = 51;
        public const int SYMBOL_SPREAD_FLOAT = 44;
        public const int SYMBOL_TRADE_CALC_MODE = 29;
        public const int SYMBOL_TRADE_EXEMODE = 33;
        public const int SYMBOL_SWAP_MODE = 37;
        public const int SYMBOL_SWAP_ROLLOVER3DAYS = 39;
        public const int SYMBOL_EXPIRATION_MODE = 49;
        public const int SYMBOL_ORDER_MODE = 71;
        public const int SYMBOL_START_TIME = 45;
        public const int SYMBOL_EXPIRATION_TIME = 46;
        public const int SYMBOL_TICKS_BOOKDEPTH = 42;
        public const int SYMBOL_SESSION_DEALS = 56;
        public const int SYMBOL_ORDER_GTC_MODE = 80;

        // ENUM_SYMBOL_INFO_DOUBLE - the remaining double properties of a symbol.
        public const int SYMBOL_TRADE_TICK_VALUE_PROFIT = 53;
        public const int SYMBOL_TRADE_TICK_VALUE_LOSS = 54;
        public const int SYMBOL_VOLUME_LIMIT = 55;
        public const int SYMBOL_SWAP_LONG = 58;
        public const int SYMBOL_SWAP_SHORT = 59;
        public const int SYMBOL_MARGIN_INITIAL = 62;
        public const int SYMBOL_MARGIN_MAINTENANCE = 63;
        public const int SYMBOL_MARGIN_HEDGED = 64;
        public const int SYMBOL_SESSION_VOLUME = 57;
        public const int SYMBOL_POINT_VALUE = 65;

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
        public const int DEAL_SL = 16;              // ENUM_DEAL_PROPERTY_DOUBLE: the deal's stop loss
        public const int DEAL_TP = 17;              // ENUM_DEAL_PROPERTY_DOUBLE: the deal's take profit

        // ENUM_ACCOUNT_INFO_DOUBLE - double properties of the account.
        public const int ACCOUNT_BALANCE = 0;
        public const int ACCOUNT_CREDIT = 1;
        public const int ACCOUNT_PROFIT = 2;
        public const int ACCOUNT_EQUITY = 3;
        public const int ACCOUNT_MARGIN = 4;
        public const int ACCOUNT_MARGIN_FREE = 5;
        public const int ACCOUNT_FREEMARGIN = 5;   // the old name for ACCOUNT_MARGIN_FREE
        public const int ACCOUNT_MARGIN_LEVEL = 6;
        public const int ACCOUNT_MARGIN_SO_CALL = 7;
        public const int ACCOUNT_MARGIN_SO_SO = 10;
        public const int ACCOUNT_MARGIN_INITIAL = 8;
        public const int ACCOUNT_MARGIN_MAINTENANCE = 9;
        public const int ACCOUNT_ASSETS = 10;
        public const int ACCOUNT_LIABILITIES = 11;
        public const int ACCOUNT_COMMISSION_BLOCKED = 12;

        // ENUM_ACCOUNT_INFO_INTEGER - int/long properties of the account.
        public const int ACCOUNT_LOGIN = 0;
        public const int ACCOUNT_TRADE_MODE = 32;
        // ENUM_ACCOUNT_TRADE_MODE values.
        public const int ACCOUNT_TRADE_MODE_DEMO = 0;
        public const int ACCOUNT_TRADE_MODE_CONTEST = 1;
        public const int ACCOUNT_TRADE_MODE_REAL = 2;
        public const int ACCOUNT_LEVERAGE = 35;
        public const int ACCOUNT_TRADE_ALLOWED = 37;
        public const int ACCOUNT_TRADE_EXPERT = 38;
        public const int ACCOUNT_MARGIN_MODE = 43;

        // ENUM_PLOT_PROPERTY_INTEGER - indicator plot properties (PlotIndexSetInteger).
        public const int PLOT_ARROW = 1;
        public const int PLOT_ARROW_SHIFT = 2;
        public const int PLOT_DRAW_BEGIN = 3;
        public const int PLOT_DRAW_TYPE = 4;
        public const int PLOT_SHOW_DATA = 5;
        public const int PLOT_SHIFT = 6;
        public const int PLOT_LINE_STYLE = 7;
        public const int PLOT_LINE_WIDTH = 8;
        public const int PLOT_COLOR_INDEXES = 9;
        public const int PLOT_LINE_COLOR = 10;
        public const int ACCOUNT_CURRENCY_DIGITS = 44;

        // ENUM_TERMINAL_INFO_INTEGER - int/long properties of the terminal.
        public const int TERMINAL_BUILD = 2;
        public const int TERMINAL_CONNECTED = 6;
        public const int TERMINAL_TRADE_ALLOWED = 11;
        public const int TERMINAL_EXPERT_ENABLED = 13;

        // ENUM_SERIES_INFO_INTEGER - timeseries properties (SeriesInfoInteger).
        public const int SERIES_BARS_COUNT = 0;
        public const int SERIES_FIRSTDATE = 1;
        public const int SERIES_LASTBAR_DATE = 2;
        public const int SERIES_SERVER_FIRSTDATE = 3;
        public const int SERIES_TERMINAL_FIRSTDATE = 4;
        public const int SERIES_SYNCHRONIZED = 5;

        // ENUM_ORDER_TYPE_FILLING - order fill policy.
        public const int ORDER_FILLING_FOK = 0;
        public const int ORDER_FILLING_IOC = 1;
        public const int ORDER_FILLING_RETURN = 2;
        public const int ORDER_FILLING_BOC = 3;
        // ENUM_SYMBOL_INFO_INTEGER: the symbol's permitted fill modes; the flag values are ENUM_SYMBOL_FILLING_MODE.
        public const int SYMBOL_FILLING_MODE = 40;
        public const int SYMBOL_FILLING_FOK = 1;
        public const int SYMBOL_FILLING_IOC = 2;
        public const int SYMBOL_FILLING_BOC = 4;

        // ENUM_ORDER_TYPE_TIME - order expiration policy.
        public const int ORDER_TIME_GTC = 0;
        public const int ORDER_TIME_DAY = 1;
        public const int ORDER_TIME_SPECIFIED = 2;
        public const int ORDER_TIME_SPECIFIED_DAY = 3;

        // ENUM_MQL_INFO_INTEGER - properties of the running MQL program (MQLInfoInteger).
        public const int MQL_PROGRAM_TYPE = 0;
        public const int MQL_DLLS_ALLOWED = 1;
        public const int MQL_TRADE_ALLOWED = 2;
        public const int MQL_SIGNALS_ALLOWED = 3;
        public const int MQL_DEBUG = 4;
        public const int MQL_PROFILER = 5;
        public const int MQL_TESTER = 6;
        public const int MQL_FORWARD = 7;
        public const int MQL_OPTIMIZATION = 8;
        public const int MQL_VISUAL_MODE = 9;
        public const int MQL_FRAME_MODE = 10;
        public const int MQL_LICENSE_TYPE = 11;

        // File open flags and seek origins.
        public const int FILE_READ = 1;
        public const int FILE_WRITE = 2;
        public const int FILE_BIN = 4;
        public const int FILE_CSV = 8;
        public const int FILE_TXT = 16;
        public const int FILE_ANSI = 32;
        public const int FILE_UNICODE = 64;
        public const int FILE_SHARE_READ = 128;
        public const int FILE_SHARE_WRITE = 256;
        public const int FILE_SHARE_DELETE = 512;
        public const int FILE_COMMON = 4096;
        public const int SEEK_SET = 0;
        public const int SEEK_CUR = 1;
        public const int SEEK_END = 2;

        // MQL4 MarketInfo() request identifiers (ENUM-less ints in MQL4; kept for ported EAs).
        public const int MODE_OPEN = 0;
        public const int MODE_LOW = 1;
        public const int MODE_HIGH = 2;
        public const int MODE_CLOSE = 3;
        public const int MODE_VOLUME = 4;
        public const int MODE_TIME = 5;
        public const int MODE_BID = 9;
        public const int MODE_ASK = 10;
        public const int MODE_POINT = 11;
        public const int MODE_DIGITS = 12;
        public const int MODE_SPREAD = 13;
        public const int MODE_STOPLEVEL = 14;
        public const int MODE_LOTSIZE = 15;
        public const int MODE_TICKVALUE = 16;
        public const int MODE_TICKSIZE = 17;
        public const int MODE_SWAPLONG = 18;
        public const int MODE_SWAPSHORT = 19;
        public const int MODE_STARTING = 20;
        public const int MODE_EXPIRATION = 21;
        public const int MODE_TRADEALLOWED = 22;
        public const int MODE_MINLOT = 23;
        public const int MODE_LOTSTEP = 24;
        public const int MODE_MAXLOT = 25;
        public const int MODE_SWAPTYPE = 26;
        public const int MODE_PROFITCALCMODE = 27;
        public const int MODE_MARGINCALCMODE = 28;
        public const int MODE_MARGININIT = 29;
        public const int MODE_MARGINMAINTENANCE = 30;
        public const int MODE_MARGINHEDGED = 31;
        public const int MODE_MARGINREQUIRED = 32;
        public const int MODE_FREEZELEVEL = 33;

        // ENUM_TRADE_REQUEST_ACTIONS - MqlTradeRequest.action.
        public const int TRADE_ACTION_DEAL = 1;
        public const int TRADE_ACTION_PENDING = 5;
        public const int TRADE_ACTION_SLTP = 6;
        public const int TRADE_ACTION_MODIFY = 7;
        public const int TRADE_ACTION_REMOVE = 8;
        public const int TRADE_ACTION_CLOSE_BY = 10;

        // Common server return codes (MqlTradeResult.retcode).
        public const int TRADE_RETCODE_REQUOTE = 10004;
        public const int TRADE_RETCODE_REJECT = 10006;
        public const int TRADE_RETCODE_CANCEL = 10007;
        public const int TRADE_RETCODE_PLACED = 10008;
        public const int TRADE_RETCODE_DONE = 10009;
        public const int TRADE_RETCODE_DONE_PARTIAL = 10010;
        public const int TRADE_RETCODE_ERROR = 10011;
        public const int TRADE_RETCODE_TIMEOUT = 10012;
        public const int TRADE_RETCODE_INVALID = 10013;
        public const int TRADE_RETCODE_INVALID_VOLUME = 10014;
        public const int TRADE_RETCODE_INVALID_PRICE = 10015;
        public const int TRADE_RETCODE_INVALID_STOPS = 10016;
        public const int TRADE_RETCODE_TRADE_DISABLED = 10017;
        public const int TRADE_RETCODE_MARKET_CLOSED = 10018;
        public const int TRADE_RETCODE_NO_MONEY = 10019;
        public const int TRADE_RETCODE_PRICE_CHANGED = 10020;
        public const int TRADE_RETCODE_PRICE_OFF = 10021;
        public const int TRADE_RETCODE_INVALID_EXPIRATION = 10022;
        public const int TRADE_RETCODE_ORDER_CHANGED = 10023;
        public const int TRADE_RETCODE_TOO_MANY_REQUESTS = 10024;
        public const int TRADE_RETCODE_NO_CHANGES = 10025;
        public const int TRADE_RETCODE_SERVER_DISABLES_AT = 10026;
        public const int TRADE_RETCODE_CLIENT_DISABLES_AT = 10027;
        public const int TRADE_RETCODE_LOCKED = 10028;
        public const int TRADE_RETCODE_FROZEN = 10029;
        public const int TRADE_RETCODE_INVALID_FILL = 10030;
        public const int TRADE_RETCODE_CONNECTION = 10031;
        public const int TRADE_RETCODE_ONLY_REAL = 10032;
        public const int TRADE_RETCODE_LIMIT_ORDERS = 10033;
        public const int TRADE_RETCODE_LIMIT_VOLUME = 10034;
        public const int TRADE_RETCODE_INVALID_ORDER = 10035;
        public const int TRADE_RETCODE_POSITION_CLOSED = 10036;
        public const int TRADE_RETCODE_INVALID_CLOSE_VOLUME = 10038;
        public const int TRADE_RETCODE_CLOSE_ORDER_EXIST = 10039;
        public const int TRADE_RETCODE_LIMIT_POSITIONS = 10040;
        public const int TRADE_RETCODE_REJECT_CANCEL = 10041;
        public const int TRADE_RETCODE_LONG_ONLY = 10042;
        public const int TRADE_RETCODE_SHORT_ONLY = 10043;
        public const int TRADE_RETCODE_CLOSE_ONLY = 10044;
        public const int TRADE_RETCODE_FIFO_CLOSE = 10045;
        public const int TRADE_RETCODE_HEDGE_PROHIBITED = 10046;

        // ENUM_TRADE_TRANSACTION_TYPE - MqlTradeTransaction.type.
        public const int TRADE_TRANSACTION_ORDER_ADD = 0;
        public const int TRADE_TRANSACTION_ORDER_UPDATE = 1;
        public const int TRADE_TRANSACTION_ORDER_DELETE = 2;
        public const int TRADE_TRANSACTION_DEAL_ADD = 6;
        public const int TRADE_TRANSACTION_DEAL_UPDATE = 7;
        public const int TRADE_TRANSACTION_DEAL_DELETE = 8;
        public const int TRADE_TRANSACTION_HISTORY_ADD = 9;
        public const int TRADE_TRANSACTION_HISTORY_UPDATE = 10;
        public const int TRADE_TRANSACTION_HISTORY_DELETE = 11;
        public const int TRADE_TRANSACTION_POSITION = 12;
        public const int TRADE_TRANSACTION_REQUEST = 13;

        // ENUM_DEAL_TYPE / ENUM_DEAL_ENTRY.
        public const int DEAL_TYPE_BUY = 0;
        public const int DEAL_TYPE_SELL = 1;
        public const int DEAL_TYPE_BALANCE = 2;
        public const int DEAL_TYPE_CREDIT = 3;
        public const int DEAL_TYPE_CHARGE = 4;
        public const int DEAL_TYPE_CORRECTION = 5;
        public const int DEAL_TYPE_BONUS = 6;
        public const int DEAL_TYPE_COMMISSION = 7;
        public const int DEAL_ENTRY_IN = 0;
        public const int DEAL_ENTRY_OUT = 1;
        public const int DEAL_ENTRY_INOUT = 2;
        public const int DEAL_ENTRY_OUT_BY = 3;

        // ENUM_INDEXBUFFER_TYPE - SetIndexBuffer type.
        public const int INDICATOR_DATA = 0;
        public const int INDICATOR_COLOR_INDEX = 1;
        public const int INDICATOR_CALCULATIONS = 2;

        // More ENUM_SYMBOL_INFO_INTEGER properties seen in the corpus (SYMBOL_SPREAD, SYMBOL_TRADE_STOPS_LEVEL and
        // SYMBOL_TRADE_CONTRACT_SIZE are defined above with the other symbol properties).
        public const int SYMBOL_TRADE_FREEZE_LEVEL = 41;

        // Code pages for StringToCharArray/CharArrayToString.
        public const int CP_ACP = 0;
        public const int CP_OEMCP = 1;
        public const int CP_MACCP = 2;
        public const int CP_THREAD_ACP = 3;
        public const int CP_SYMBOL = 42;
        public const int CP_UTF7 = 65000;
        public const int CP_UTF8 = 65001;

        // The pre-build-600 MQL5 beta names (MQL5_*), kept as aliases of the ENUM_MQL_INFO_INTEGER values so old EAs
        // that call MQL5InfoInteger(MQL5_DEBUGGING) still compile.
        public const int MQL5_PROGRAM_TYPE = MQL_PROGRAM_TYPE;
        public const int MQL5_DLLS_ALLOWED = MQL_DLLS_ALLOWED;
        public const int MQL5_TRADE_ALLOWED = MQL_TRADE_ALLOWED;
        public const int MQL5_DEBUGGING = MQL_DEBUG;
        public const int MQL5_PROFILER = MQL_PROFILER;
        public const int MQL5_TESTER = MQL_TESTER;
        public const int MQL5_OPTIMIZATION = MQL_OPTIMIZATION;
        public const int MQL5_FORWARD = MQL_FORWARD;
        public const int MQL5_PROGRAM_NAME = MQL_PROGRAM_NAME;
        public const int MQL5_PROGRAM_PATH = MQL_PROGRAM_PATH;
        public const int MQL5_TESTING = MQL_TESTER;
        public const int MQL5_VISUAL_MODE = MQL_VISUAL_MODE;
        public const int MQL5_FRAME_MODE = MQL_FRAME_MODE;
        public const int MQL5_LICENSE_TYPE = MQL_LICENSE_TYPE;

        // ENUM_PROGRAM_TYPE - the kind of MQL program (MQLInfoInteger(MQL_PROGRAM_TYPE)).
        public const int PROGRAM_SCRIPT = 0;
        public const int PROGRAM_EXPERT = 1;
        public const int PROGRAM_INDICATOR = 2;
        public const int PROGRAM_SERVICE = 3;

        // ENUM_TERMINAL_INFO_INTEGER - more of the terminal's integer properties (TERMINAL_BUILD/CONNECTED/
        // TRADE_ALLOWED/EXPERT_ENABLED are defined above).
        public const int TERMINAL_DLLS_ALLOWED = 7;
        public const int TERMINAL_EMAIL_ENABLED = 9;
        public const int TERMINAL_FTP_ENABLED = 10;
        public const int TERMINAL_NOTIFICATIONS_ENABLED = 11;
        public const int TERMINAL_MQID = 12;
        public const int TERMINAL_MAXBARS = 13;
        public const int TERMINAL_CODEPAGE = 15;
        public const int TERMINAL_MEMORY_PHYSICAL = 16;
        public const int TERMINAL_MEMORY_TOTAL = 17;
        public const int TERMINAL_MEMORY_AVAILABLE = 18;
        public const int TERMINAL_MEMORY_USED = 19;
        public const int TERMINAL_X64 = 20;
        public const int TERMINAL_OPENCL_SUPPORT = 21;
        public const int TERMINAL_COMMUNITY_ACCOUNT = 22;
        public const int TERMINAL_COMMUNITY_CONNECTION = 23;
        public const int TERMINAL_CPU_CORES = 24;
        public const int TERMINAL_DISK_SPACE = 25;
        public const int TERMINAL_SCREEN_DPI = 27;
        public const int TERMINAL_PING_LAST = 28;
        public const int TERMINAL_VPS = 35;
        public const int TERMINAL_KEYSTATE_ESCAPE = 1001;

        // ENUM_DEAL_REASON - why a deal happened.
        public const int DEAL_REASON_CLIENT = 0;
        public const int DEAL_REASON_MOBILE = 1;
        public const int DEAL_REASON_WEB = 2;
        public const int DEAL_REASON_EXPERT = 3;
        public const int DEAL_REASON_SL = 4;
        public const int DEAL_REASON_TP = 5;
        public const int DEAL_REASON_SO = 6;
        public const int DEAL_REASON_ROLLOVER = 7;
        public const int DEAL_REASON_VMARGIN = 8;
        public const int DEAL_REASON_SPLIT = 9;

        // ENUM_MQL_INFO_STRING / ENUM_TERMINAL_INFO_STRING / ENUM_ACCOUNT_INFO_STRING.
        public const int MQL_PROGRAM_NAME = 0;
        public const int MQL_PROGRAM_PATH = 1;
        public const int TERMINAL_COMPANY = 0;
        public const int TERMINAL_NAME = 1;
        public const int TERMINAL_PATH = 2;
        public const int TERMINAL_DATA_PATH = 3;
        public const int TERMINAL_COMMONDATA_PATH = 4;
        public const int TERMINAL_LANGUAGE = 5;
        public const int ACCOUNT_NAME = 0;
        public const int ACCOUNT_SERVER = 1;
        public const int ACCOUNT_CURRENCY = 2;
        public const int ACCOUNT_COMPANY = 3;

        // ENUM_STATISTICS - the strategy tester figures (TesterStatistics).
        public const int STAT_INITIAL_DEPOSIT = 0;
        public const int STAT_WITHDRAWAL = 1;
        public const int STAT_PROFIT = 2;
        public const int STAT_GROSS_PROFIT = 3;
        public const int STAT_GROSS_LOSS = 4;
        public const int STAT_MAX_PROFITTRADE = 5;
        public const int STAT_MAX_LOSSTRADE = 6;
        public const int STAT_CONPROFITMAX = 7;
        public const int STAT_CONLOSSMAX = 11;
        public const int STAT_BALANCEMIN = 15;
        public const int STAT_BALANCE_DD = 16;
        public const int STAT_BALANCEDD_PERCENT = 17;
        public const int STAT_BALANCE_DDREL_PERCENT = 18;
        public const int STAT_EQUITYMIN = 20;
        public const int STAT_EQUITY_DD = 21;
        public const int STAT_EQUITYDD_PERCENT = 22;
        public const int STAT_EQUITY_DDREL_PERCENT = 23;
        public const int STAT_EXPECTED_PAYOFF = 25;
        public const int STAT_PROFIT_FACTOR = 26;
        public const int STAT_RECOVERY_FACTOR = 27;
        public const int STAT_SHARPE_RATIO = 28;
        public const int STAT_MIN_MARGINLEVEL = 29;
        public const int STAT_DEALS = 30;
        public const int STAT_TRADES = 31;
        public const int STAT_PROFIT_TRADES = 32;
        public const int STAT_LOSS_TRADES = 33;
        public const int STAT_SHORT_TRADES = 34;
        public const int STAT_LONG_TRADES = 35;
        public const int STAT_BALANCE_DD_RELATIVE = 19;
        public const int STAT_EQUITY_DD_RELATIVE = 24;

        // ENUM_CUSTOMIND_PROPERTY_INTEGER - custom indicator properties (IndicatorSetInteger).
        public const int INDICATOR_DIGITS = 0;
        public const int INDICATOR_HEIGHT = 1;
        public const int INDICATOR_LEVELS = 2;
        public const int INDICATOR_LEVELCOLOR = 3;
        public const int INDICATOR_LEVELSTYLE = 4;
        public const int INDICATOR_LEVELWIDTH = 5;

        // ENUM_ORDER_PROPERTY_INTEGER / _DOUBLE / _STRING - an order's fields (OrderGet*).
        public const int ORDER_TIME_SETUP = 0;
        public const int ORDER_TYPE = 1;
        public const int ORDER_STATE = 2;
        public const int ORDER_TIME_EXPIRATION = 3;
        public const int ORDER_TIME_DONE = 4;
        public const int ORDER_TIME_SETUP_MSC = 5;
        public const int ORDER_TIME_DONE_MSC = 6;
        public const int ORDER_TYPE_FILLING = 7;
        public const int ORDER_TYPE_TIME = 8;
        public const int ORDER_MAGIC = 9;
        public const int ORDER_REASON = 10;
        public const int ORDER_POSITION_ID = 11;
        public const int ORDER_POSITION_BY_ID = 12;
        public const int ORDER_TICKET = 13;
        public const int ORDER_VOLUME_INITIAL = 20;
        public const int ORDER_VOLUME_CURRENT = 21;
        public const int ORDER_PRICE_OPEN = 22;
        public const int ORDER_SL = 23;
        public const int ORDER_TP = 24;
        public const int ORDER_PRICE_CURRENT = 25;
        public const int ORDER_PRICE_STOPLIMIT = 26;
        public const int ORDER_SYMBOL = 30;
        public const int ORDER_COMMENT = 31;
        public const int ORDER_EXTERNAL_ID = 32;

        // ENUM_FILE_PROPERTY_INTEGER - a file's properties (FileGetInteger).
        public const int FILE_EXISTS = 0;
        public const int FILE_CREATE_DATE = 1;
        public const int FILE_MODIFY_DATE = 2;
        public const int FILE_ACCESS_DATE = 3;
        public const int FILE_SIZE = 4;
        public const int FILE_POSITION = 5;
        public const int FILE_END = 6;
        public const int FILE_LINE_END = 7;
        public const int FILE_IS_COMMON = 8;
        public const int FILE_IS_TEXT = 9;
        public const int FILE_IS_BINARY = 10;
        public const int FILE_IS_CSV = 11;
        public const int FILE_IS_ANSI = 12;
        public const int FILE_IS_READABLE = 13;
        public const int FILE_IS_WRITABLE = 14;

        // ENUM_CUSTOMIND_PROPERTY_STRING - custom indicator string properties.
        public const int INDICATOR_SHORTNAME = 0;
        public const int INDICATOR_LEVELTEXT = 1;

        // ENUM_OBJECT_PROPERTY_INTEGER / _DOUBLE / _STRING - chart object properties (ObjectSet*/ObjectGet*).
        public const int OBJPROP_TIME = 2;
        public const int OBJPROP_SELECTED = 4;
        public const int OBJPROP_SELECTABLE = 9;

        // ENUM_CHART_EVENT - the events delivered to OnChartEvent.
        public const int CHARTEVENT_KEYDOWN = 0;
        public const int CHARTEVENT_MOUSE_MOVE = 1;
        public const int CHARTEVENT_MOUSE_WHEEL = 2;
        public const int CHARTEVENT_CHART_CHANGE = 3;
        public const int CHARTEVENT_CLICK = 9;
        public const int CHARTEVENT_OBJECT_CLICK = 10;
        public const int CHARTEVENT_OBJECT_DRAG = 11;
        public const int CHARTEVENT_OBJECT_ENDEDIT = 12;
        public const int CHARTEVENT_OBJECT_CREATE = 1000;
        public const int CHARTEVENT_OBJECT_CHANGE = 1001;
        public const int CHARTEVENT_OBJECT_DELETE = 1002;
        public const int CHARTEVENT_CUSTOM = 1000000;
        public const int CHARTEVENT_CUSTOM_LAST = 1065535;
        public const int OBJPROP_CREATETIME = 5;
        public const int OBJPROP_COLOR = 6;
        public const int OBJPROP_STYLE = 7;
        public const int OBJPROP_WIDTH = 8;
        public const int OBJPROP_BACK = 9;
        public const int OBJPROP_FILL = 10;
        public const int OBJPROP_READONLY = 11;
        public const int OBJPROP_LEVELS = 12;
        public const int OBJPROP_LEVELCOLOR = 13;
        public const int OBJPROP_LEVELSTYLE = 14;
        public const int OBJPROP_LEVELWIDTH = 15;
        public const int OBJPROP_ALIGN = 16;
        public const int OBJPROP_FONTSIZE = 100;
        public const int OBJPROP_RAY_LEFT = 101;
        public const int OBJPROP_RAY_RIGHT = 102;
        public const int OBJPROP_RAY = 103;
        public const int OBJPROP_ELLIPSE = 104;
        public const int OBJPROP_ARROWCODE = 105;
        public const int OBJPROP_TIMEFRAMES = 106;
        public const int OBJPROP_ANCHOR = 107;
        public const int OBJPROP_XDISTANCE = 108;
        public const int OBJPROP_YDISTANCE = 109;
        public const int OBJPROP_DRAWLINES = 110;
        public const int OBJPROP_STATE = 111;
        public const int OBJPROP_CHART_ID = 112;
        public const int OBJPROP_XSIZE = 113;
        public const int OBJPROP_YSIZE = 114;
        public const int OBJPROP_XOFFSET = 115;
        public const int OBJPROP_YOFFSET = 116;
        public const int OBJPROP_PERIOD = 117;
        public const int OBJPROP_DATE_SCALE = 118;
        public const int OBJPROP_PRICE_SCALE = 119;
        public const int OBJPROP_CHART_SCALE = 120;
        public const int OBJPROP_BGCOLOR = 121;
        public const int OBJPROP_CORNER = 122;
        public const int OBJPROP_BORDER_TYPE = 123;
        public const int OBJPROP_BORDER_COLOR = 124;
        public const int OBJPROP_ZORDER = 207;
        public const int OBJPROP_HIDDEN = 208;
        public const int OBJPROP_PRICE = 1;          // _DOUBLE
        // MQL4 legacy ObjectSet property ids (anchor point coordinates and a few drawing attributes).
        public const int OBJPROP_TIME1 = 0;
        public const int OBJPROP_PRICE1 = 1;
        public const int OBJPROP_TIME2 = 2;
        public const int OBJPROP_PRICE2 = 3;
        public const int OBJPROP_TIME3 = 4;
        public const int OBJPROP_PRICE3 = 5;
        public const int OBJPROP_FIBOLEVELS = 200;
        public const int OBJPROP_FIRSTLEVEL = 210;
        public const int OBJPROP_LEVELVALUE = 1012;
        public const int OBJPROP_SCALE = 1013;
        public const int OBJPROP_ANGLE = 1014;
        public const int OBJPROP_DEVIATION = 1015;
        public const int OBJPROP_NAME = 2100;        // _STRING
        public const int OBJPROP_TEXT = 2101;
        public const int OBJPROP_TOOLTIP = 2102;
        public const int OBJPROP_LEVELTEXT = 2103;
        public const int OBJPROP_FONT = 2104;
        public const int OBJPROP_BMPFILE = 2105;
        public const int OBJPROP_SYMBOL = 2106;

        // ENUM_SYMBOL_INFO_STRING - a symbol's string properties (SymbolInfoString).
        public const int SYMBOL_CURRENCY_BASE = 22;
        public const int SYMBOL_CURRENCY_PROFIT = 23;
        public const int SYMBOL_CURRENCY_MARGIN = 24;
        public const int SYMBOL_BANK = 25;
        public const int SYMBOL_DESCRIPTION = 26;
        public const int SYMBOL_FORMULA = 27;
        public const int SYMBOL_ISIN = 28;
        public const int SYMBOL_PAGE = 29;
        public const int SYMBOL_PATH = 30;
        public const int SYMBOL_CATEGORY = 31;

        // ENUM_OBJECT - chart object types (ObjectCreate).
        public const int OBJ_VLINE = 0;
        public const int OBJ_HLINE = 1;
        public const int OBJ_TREND = 2;
        public const int OBJ_TRENDBYANGLE = 3;
        public const int OBJ_CYCLES = 4;
        public const int OBJ_ARROWED_LINE = 5;
        public const int OBJ_CHANNEL = 6;
        public const int OBJ_STDDEVCHANNEL = 7;
        public const int OBJ_REGRESSION = 8;
        public const int OBJ_PITCHFORK = 9;
        public const int OBJ_GANNLINE = 10;
        public const int OBJ_GANNFAN = 11;
        public const int OBJ_GANNGRID = 12;
        public const int OBJ_FIBO = 13;
        public const int OBJ_FIBOTIMES = 14;
        public const int OBJ_FIBOFAN = 15;
        public const int OBJ_FIBOARC = 16;
        public const int OBJ_FIBOCHANNEL = 17;
        public const int OBJ_EXPANSION = 18;
        public const int OBJ_ELLIOTWAVE5 = 19;
        public const int OBJ_ELLIOTWAVE3 = 20;
        public const int OBJ_RECTANGLE = 21;
        public const int OBJ_TRIANGLE = 22;
        public const int OBJ_ELLIPSE = 23;
        public const int OBJ_ARROW_THUMB_UP = 24;
        public const int OBJ_ARROW_THUMB_DOWN = 25;
        public const int OBJ_ARROW_UP = 26;
        public const int OBJ_ARROW_DOWN = 27;
        public const int OBJ_ARROW_STOP = 28;
        public const int OBJ_ARROW_CHECK = 29;
        public const int OBJ_ARROW_LEFT_PRICE = 30;
        public const int OBJ_ARROW_RIGHT_PRICE = 31;
        public const int OBJ_ARROW_BUY = 32;
        public const int OBJ_ARROW_SELL = 33;
        public const int OBJ_ARROW = 34;
        public const int OBJ_TEXT = 35;
        public const int OBJ_LABEL = 36;
        public const int OBJ_BUTTON = 37;
        public const int OBJ_CHART = 38;
        public const int OBJ_BITMAP = 39;
        public const int OBJ_BITMAP_LABEL = 40;
        public const int OBJ_EDIT = 41;
        public const int OBJ_EVENT = 42;
        public const int OBJ_RECTANGLE_LABEL = 43;

        // ENUM_BASE_CORNER / ENUM_ANCHOR_POINT / ENUM_ALIGN_MODE / ENUM_BORDER_TYPE - object placement.
        public const int CORNER_LEFT_UPPER = 0;
        public const int CORNER_LEFT_LOWER = 1;
        public const int CORNER_RIGHT_LOWER = 2;
        public const int CORNER_RIGHT_UPPER = 3;
        public const int ANCHOR_LEFT_UPPER = 0;
        public const int ANCHOR_LEFT = 1;
        public const int ANCHOR_LEFT_LOWER = 2;
        public const int ANCHOR_LOWER = 3;
        public const int ANCHOR_RIGHT_LOWER = 4;
        public const int ANCHOR_RIGHT = 5;
        public const int ANCHOR_RIGHT_UPPER = 6;
        public const int ANCHOR_UPPER = 7;
        public const int ANCHOR_CENTER = 8;
        public const int ANCHOR_TOP = 9;
        public const int ANCHOR_BOTTOM = 10;
        public const int ALIGN_LEFT = 0;
        public const int ALIGN_RIGHT = 1;
        public const int ALIGN_CENTER = 2;
        public const int BORDER_FLAT = 0;
        public const int BORDER_RAISED = 1;
        public const int BORDER_SUNKEN = 2;

        // SYMBOL_TRADE_MODE (ENUM_SYMBOL_INFO_INTEGER) and its ENUM_SYMBOL_TRADE_MODE values.
        public const int SYMBOL_TRADE_MODE = 35;
        public const int SYMBOL_TRADE_MODE_DISABLED = 0;
        public const int SYMBOL_TRADE_MODE_LONGONLY = 1;
        public const int SYMBOL_TRADE_MODE_SHORTONLY = 2;
        public const int SYMBOL_TRADE_MODE_CLOSEONLY = 3;
        public const int SYMBOL_TRADE_MODE_FULL = 4;

        // ENUM_DAY_OF_WEEK.
        public const int SUNDAY = 0;
        public const int MONDAY = 1;
        public const int TUESDAY = 2;
        public const int WEDNESDAY = 3;
        public const int THURSDAY = 4;
        public const int FRIDAY = 5;
        public const int SATURDAY = 6;

        // MQL4 order-selection pools and modes.
        public const int SELECT_BY_POS = 0;
        public const int SELECT_BY_TICKET = 1;
        public const int MODE_TRADES = 0;
        public const int MODE_HISTORY = 1;
        public const int WHOLE_ARRAY = -1;

        // MQL4 order operation codes (OrderSend cmd / OrderType result).
        public const int OP_BUY = 0;
        public const int OP_SELL = 1;
        public const int OP_BUYLIMIT = 2;
        public const int OP_SELLLIMIT = 3;
        public const int OP_BUYSTOP = 4;
        public const int OP_SELLSTOP = 5;

        // ENUM_DATETIME flags for TimeToString.
        public const int TIME_DATE = 1;
        public const int TIME_MINUTES = 2;
        public const int TIME_SECONDS = 4;

        // ENUM_LINE_STYLE - plot/object line styles.
        public const int STYLE_SOLID = 0;
        public const int STYLE_DASH = 1;
        public const int STYLE_DOT = 2;
        public const int STYLE_DASHDOT = 3;
        public const int STYLE_DASHDOTDOT = 4;

        // ENUM_DRAW_TYPE - how an indicator buffer is drawn.
        public const int DRAW_NONE = 0;
        public const int DRAW_LINE = 1;
        public const int DRAW_SECTION = 2;
        public const int DRAW_HISTOGRAM = 3;
        public const int DRAW_HISTOGRAM2 = 4;
        public const int DRAW_ARROW = 5;
        public const int DRAW_ZIGZAG = 6;
        public const int DRAW_FILLING = 7;
        public const int DRAW_BARS = 8;
        public const int DRAW_CANDLES = 9;
        public const int DRAW_COLOR_LINE = 10;
        public const int DRAW_COLOR_SECTION = 11;
        public const int DRAW_COLOR_HISTOGRAM = 12;
        public const int DRAW_COLOR_HISTOGRAM2 = 13;
        public const int DRAW_COLOR_ARROW = 14;
        public const int DRAW_COLOR_ZIGZAG = 15;
        public const int DRAW_COLOR_BARS = 16;
        public const int DRAW_COLOR_CANDLES = 17;

        // ENUM_PLOT_PROPERTY - the entries missing from the family defined above.
        public const int PLOT_EMPTY_VALUE = 11;
        public const int PLOT_LABEL = 12;

        // ENUM_CHART_PROPERTY - ChartSetInteger/Double/String properties.
        public const int CHART_SHOW = 1;
        public const int CHART_IS_OBJECT = 2;
        public const int CHART_BRING_TO_TOP = 3;
        public const int CHART_MOUSE_SCROLL = 4;
        public const int CHART_EVENT_MOUSE_WHEEL = 5;
        public const int CHART_EVENT_MOUSE_MOVE = 6;
        public const int CHART_EVENT_OBJECT_CREATE = 7;
        public const int CHART_EVENT_OBJECT_DELETE = 8;
        public const int CHART_MODE = 9;
        public const int CHART_FOREGROUND = 10;
        public const int CHART_SHIFT = 11;
        public const int CHART_AUTOSCROLL = 12;
        public const int CHART_SCALE = 14;
        public const int CHART_SHOW_GRID = 23;
        public const int CHART_CONTEXT_MENU = 45;
        public const int CHART_COLOR_BACKGROUND = 100;
        public const int CHART_COLOR_FOREGROUND = 101;
        public const int CHART_WIDTH_IN_BARS = 109;
        public const int CHART_WIDTH_IN_PIXELS = 110;
        public const int CHART_HEIGHT_IN_PIXELS = 111;
        public const int CHART_VISIBLE_BARS = 120;
        public const int CHART_WINDOWS_TOTAL = 121;
        public const int CHART_FIRST_VISIBLE_BAR = 123;
        public const int CHART_WINDOW_HANDLE = 125;
        public const int CHART_PRICE_MIN = 131;
        public const int CHART_PRICE_MAX = 132;

        // ENUM_COPY_TICKS flags for CopyTicks/CopyTicksRange.
        public const int COPY_TICKS_INFO = 1;
        public const int COPY_TICKS_TRADE = 2;
        public const int COPY_TICKS_ALL = 3;

        // MQL4 indicator line modes and price constants.
        public const int MODE_UPPER = 1;
        public const int MODE_LOWER = 2;
        public const int MODE_GATORJAW = 1;
        public const int MODE_GATORTEETH = 2;
        public const int MODE_GATORLIPS = 3;
        public const int BASE_LINE = 0;
        public const int GATORJAW_LINE = 0;
        public const int GATORTEETH_LINE = 1;
        public const int GATORLIPS_LINE = 2;

        // ENUM_SYMBOL_ORDER_MODE flags (SYMBOL_ORDER_MODE is a bit mask of the allowed order types).
        public const int SYMBOL_ORDER_MARKET = 1;
        public const int SYMBOL_ORDER_LIMIT = 2;
        public const int SYMBOL_ORDER_STOP = 4;
        public const int SYMBOL_ORDER_STOP_LIMIT = 8;
        public const int SYMBOL_ORDER_SL = 16;
        public const int SYMBOL_ORDER_TP = 32;
        public const int SYMBOL_ORDER_CLOSEBY = 64;

        // Object type query and the MQL4 "all timeframes" visibility flag.
        public const int OBJPROP_TYPE = 1024;
        public const int OBJ_ALL_PERIODS = -1;
        public const int OBJ_NO_PERIODS = 0;

        // The null color under the MQL5 and the C-style spellings (clrNONE is in MqlColors).
        public const int CLR_NONE = -1;

        // Win32 constants some EAs declare for user32/kernel32 imports.
        public const int MB_OK = 0;
        public const int FW_DONTCARE = 0;

        // ENUM_TICK_FLAG - which fields changed in a tick (CopyTicks).
        public const int TICK_FLAG_BID = 2;
        public const int TICK_FLAG_ASK = 4;
        public const int TICK_FLAG_LAST = 8;
        public const int TICK_FLAG_VOLUME = 16;
        public const int TICK_FLAG_BUY = 32;
        public const int TICK_FLAG_SELL = 64;

        // ENUM_SYMBOL_TRADE_EXECUTION values (SYMBOL_TRADE_EXEMODE).
        public const int SYMBOL_TRADE_EXECUTION_REQUEST = 0;
        public const int SYMBOL_TRADE_EXECUTION_INSTANT = 1;
        public const int SYMBOL_TRADE_EXECUTION_MARKET = 2;
        public const int SYMBOL_TRADE_EXECUTION_EXCHANGE = 3;

        // Custom-indicator level value property (INDICATOR_LEVELS/COLOR/STYLE/WIDTH already defined above).
        public const int INDICATOR_LEVELVALUE = 14;
        public const int CHART_CANDLES = 2;
        public const int CHART_COLOR_CANDLE_BULL = 104;
        public const int CHART_COLOR_CANDLE_BEAR = 105;
        public const int CHART_COLOR_CHART_UP = 106;
        public const int CHART_COLOR_CHART_DOWN = 108;
        public const int CHART_CROSSHAIR_TOOL = 51;

        // ENUM_TERMINAL_KEYSTATE virtual-key ids some EAs poll via TerminalInfoInteger.
        public const int TERMINAL_KEYSTATE_TAB = 9;
        public const int TERMINAL_KEYSTATE_UP = 38;
        public const int TERMINAL_KEYSTATE_DOWN = 40;

        // Indicator buffer line ids used by ADX/Ichimoku/Bollinger EAs.
        public const int PLUSDI_LINE = 1;
        public const int MINUSDI_LINE = 2;
        public const int TENKANSEN_LINE = 0;
        public const int KIJUNSEN_LINE = 1;
        public const int SENKOUSPANA_LINE = 2;
        public const int SENKOUSPANB_LINE = 3;
        public const int CHIKOUSPAN_LINE = 4;
        public const int UPPER_BAND = 1;
        public const int LOWER_BAND = 2;

        // ENUM_DEINIT_REASON (OnDeinit) and the MQL4 UninitializeReason() aliases.
        public const int REASON_PROGRAM = 0;
        public const int REASON_REMOVE = 1;
        public const int REASON_RECOMPILE = 2;
        public const int REASON_CHARTCHANGE = 3;
        public const int REASON_CHARTCLOSE = 4;
        public const int REASON_PARAMETERS = 5;
        public const int REASON_ACCOUNT = 6;
        public const int REASON_TEMPLATE = 7;
        public const int REASON_INITFAILED = 8;
        public const int REASON_CLOSE = 9;

        // ENUM_ORDER_REASON / ENUM_POSITION_REASON entries some EAs branch on.
        public const int ORDER_REASON_CLIENT = 0;
        public const int ORDER_REASON_MOBILE = 1;
        public const int ORDER_REASON_WEB = 2;
        public const int ORDER_REASON_EXPERT = 3;
        public const int ORDER_REASON_SL = 4;
        public const int ORDER_REASON_TP = 5;
        public const int ORDER_REASON_SO = 6;
    }
}
