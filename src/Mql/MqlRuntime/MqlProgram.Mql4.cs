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
    // The MQL4 trade API and the MQL4 predefined series arrays. MQL4 EAs call these as free functions; they become
    // methods on MqlProgram the way the MQL5 built-ins do. NOT-WIRED for now: the selectors report no order and the
    // operations report rejection, so an MQL4 EA compiles and smoke-runs without placing a real fill. The order
    // accessors (OrderType/OrderLots/...) read the order last selected through OrderSelect once the broker is wired.
    public abstract partial class MqlProgram
    {
        // ---- MQL4 order selection and operations -------------------------------------------------------------
        // OrderSelect has two MQL4 forms (by position or by ticket), told apart by the `select` argument.
        protected bool OrderSelect(int index, int select, int pool = MqlEnums.MODE_TRADES) => false;
        protected int OrdersHistoryTotal() => 0;

        protected int OrderSend(string symbol, int cmd, double volume, double price, int slippage,
            double stoploss, double takeprofit, string comment = "", int magic = 0, long expiration = 0, int arrowColor = 0) => -1;
        protected bool OrderClose(int ticket, double lots, double price, int slippage, int arrowColor = 0) => false;
        protected bool OrderCloseBy(int ticket, int opposite, int arrowColor = 0) => false;
        protected bool OrderModify(int ticket, double price, double stoploss, double takeprofit, long expiration, int arrowColor = 0) => false;
        protected bool OrderDelete(int ticket, int arrowColor = 0) => false;
        protected bool OrderPrint() => false;

        // ---- MQL4 accessors of the selected order (NOT-WIRED defaults) ---------------------------------------
        protected int OrderTicket() => 0;
        protected int OrderType() => 0;
        protected int OrderMagicNumber() => 0;
        protected double OrderLots() => 0.0;
        protected double OrderOpenPrice() => 0.0;
        protected double OrderClosePrice() => 0.0;
        protected double OrderStopLoss() => 0.0;
        protected double OrderTakeProfit() => 0.0;
        protected double OrderProfit() => 0.0;
        protected double OrderSwap() => 0.0;
        protected double OrderCommission() => 0.0;
        protected long OrderOpenTime() => 0;
        protected long OrderCloseTime() => 0;
        protected long OrderExpiration() => 0;
        protected string OrderSymbol() => "";
        protected string OrderComment() => "";

        // ---- MQL4 predefined series arrays -------------------------------------------------------------------
        // NOT-WIRED: empty arrays so the EA compiles; the real series come from the environment with the backtest.
        private readonly double[] _emptyD = System.Array.Empty<double>();
        private readonly long[] _emptyL = System.Array.Empty<long>();
        protected double[] Open => _emptyD;
        protected double[] High => _emptyD;
        protected double[] Low => _emptyD;
        protected double[] Close => _emptyD;
        protected long[] Time => _emptyL;
        protected long[] Volume => _emptyL;

        // ---- MQL4 technical indicators ------------------------------------------------------------------------
        // The MQL4 forms return the value directly at a given shift (an extra trailing argument), unlike the MQL5
        // forms that return an int handle; C# tells them apart by the argument count. NOT-WIRED: return 0 until the
        // Lean indicator binding arrives. iAD/iAO/iAC are omitted here because their MQL4 and MQL5 forms share the
        // same argument count and C# cannot overload on the return type alone. The parameters are MqlArg (see MqlConv):
        // MQL4 passes 0/NULL for the current symbol instead of "", and a double where a period/shift is wanted
        // (truncating it), which the strict string/int types rejected at the call (CS1503). MqlArg accepts every MQL
        // scalar; the argument count still separates the MQL4 and MQL5 forms, and a real wiring restores proper types.
        protected double iMA(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg maShift, MqlArg maMethod, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iRSI(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iCCI(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iATR(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg shift) => 0.0;
        protected double iMACD(MqlArg symbol, MqlArg tf, MqlArg fastEma, MqlArg slowEma, MqlArg signal, MqlArg appliedPrice, MqlArg mode, MqlArg shift) => 0.0;
        protected double iStochastic(MqlArg symbol, MqlArg tf, MqlArg kPeriod, MqlArg dPeriod, MqlArg slowing, MqlArg method, MqlArg priceField, MqlArg mode, MqlArg shift) => 0.0;
        protected double iBands(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg deviation, MqlArg bandsShift, MqlArg appliedPrice, MqlArg mode, MqlArg shift) => 0.0;
        protected double iSAR(MqlArg symbol, MqlArg tf, MqlArg step, MqlArg maximum, MqlArg shift) => 0.0;
        protected double iADX(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg appliedPrice, MqlArg mode, MqlArg shift) => 0.0;
        protected double iMomentum(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iWPR(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg shift) => 0.0;
        protected double iForce(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg maMethod, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iDeMarker(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg shift) => 0.0;
        protected double iOsMA(MqlArg symbol, MqlArg tf, MqlArg fastEma, MqlArg slowEma, MqlArg signal, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iBullsPower(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iBearsPower(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iStdDev(MqlArg symbol, MqlArg tf, MqlArg maPeriod, MqlArg maShift, MqlArg maMethod, MqlArg appliedPrice, MqlArg shift) => 0.0;
        protected double iEnvelopes(MqlArg symbol, MqlArg tf, MqlArg period, MqlArg maMethod, MqlArg maShift, MqlArg appliedPrice, MqlArg deviation, MqlArg mode, MqlArg shift) => 0.0;

        // MQL4 bar locators and series accessors (return the value at a shift directly); same MqlArg widening, but the
        // locators still return int (a bar index / count).
        protected int iBars(MqlArg symbol, MqlArg tf) => 0;
        protected int iBarShift(MqlArg symbol, MqlArg tf, MqlArg time, bool exact = false) => 0;
        protected int iHighest(MqlArg symbol, MqlArg tf, MqlArg type, MqlArg count, MqlArg start) => 0;
        protected int iLowest(MqlArg symbol, MqlArg tf, MqlArg type, MqlArg count, MqlArg start) => 0;
        protected double iVolume(MqlArg symbol, MqlArg tf, MqlArg shift) => 0.0;

        // MQL4 account / market helpers that the corpus calls directly.
        protected double AccountBalance() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_BALANCE);
        protected double AccountEquity() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_EQUITY);
        protected double AccountFreeMargin() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_FREE);
        protected double AccountMargin() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN);
        protected double AccountProfit() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_PROFIT);
        protected long AccountNumber() => Env.AccountInfoInteger(MqlEnums.ACCOUNT_LOGIN);
        protected int AccountLeverage() => (int)Env.AccountInfoInteger(MqlEnums.ACCOUNT_LEVERAGE);

        // MQL4 terminal-state predicates. Those the environment knows go through MQLInfoInteger; the rest are NOT-WIRED
        // to the permissive default (a headless backtest is connected, trade-enabled and never stopped).
        protected bool IsTesting() => MQLInfoInteger(MqlEnums.MQL_TESTER) != 0;
        protected bool IsOptimization() => MQLInfoInteger(MqlEnums.MQL_OPTIMIZATION) != 0;
        protected bool IsVisualMode() => MQLInfoInteger(MqlEnums.MQL_VISUAL_MODE) != 0;
        protected bool IsDemo() => true;
        protected bool IsConnected() => true;
        protected bool IsExpertEnabled() => true;
        protected bool IsTradeAllowed() => true;
        protected bool IsTradeAllowed(string symbol, long tradeTime) => true;
        protected bool IsDllsAllowed() => false;
        protected bool IsLibrariesAllowed() => false;
        protected bool IsTradeContextBusy() => false;
        protected int UninitializeReason() => 0;

        // MQL4 date/time built-ins. A datetime is a long of Unix seconds; the components are in the server (UTC here)
        // time zone, matching how MQL treats TimeCurrent(). CurTime/LocalTime are the MQL4 names of TimeCurrent/TimeLocal.
        protected long CurTime() => TimeCurrent();
        protected long LocalTime() => TimeCurrent();
        private static System.DateTime Dt(long t) => System.DateTimeOffset.FromUnixTimeSeconds(t).UtcDateTime;
        protected static int TimeYear(long t) => Dt(t).Year;
        protected static int TimeMonth(long t) => Dt(t).Month;
        protected static int TimeDay(long t) => Dt(t).Day;
        protected static int TimeHour(long t) => Dt(t).Hour;
        protected static int TimeMinute(long t) => Dt(t).Minute;
        protected static int TimeSeconds(long t) => Dt(t).Second;
        protected static int TimeDayOfWeek(long t) => (int)Dt(t).DayOfWeek;
        protected static int TimeDayOfYear(long t) => Dt(t).DayOfYear - 1;
        protected int Year() => TimeYear(TimeCurrent());
        protected int Month() => TimeMonth(TimeCurrent());
        protected int Day() => TimeDay(TimeCurrent());
        protected int Hour() => TimeHour(TimeCurrent());
        protected int Minute() => TimeMinute(TimeCurrent());
        protected int Seconds() => TimeSeconds(TimeCurrent());
        protected int DayOfWeek() => TimeDayOfWeek(TimeCurrent());
        protected int DayOfYear() => TimeDayOfYear(TimeCurrent());

        // MQL4 conversion names kept as aliases of the MQL5 String*/Time* functions.
        protected static string DoubleToStr(double value, int digits = 8) => DoubleToString(value, digits);
        protected static double StrToDouble(string value) => StringToDouble(value);
        protected static string TimeToStr(long time, int mode = 1) => TimeToString(time, mode);
        protected static long StrToTime(string value)
        { return System.DateTimeOffset.TryParse(value, out var o) ? o.ToUnixTimeSeconds() : 0L; }
        protected static int StrToInteger(string value)
        { return int.TryParse(value, out var n) ? n : 0; }

        // MQL4 account-history access (NOT-WIRED; the environment owns history, none in this smoke run).
        protected int HistoryTotal() => 0;

        // MQL4 chart-object API (NOT-WIRED, no chart in a headless backtest).
        protected double ObjectGet(string name, int prop) => 0.0;
        protected bool ObjectSet(string name, int prop, double value) => true;
        protected bool ObjectSetText(string name, string text, int fontSize = 0, string font = "", int color = 0) => true;
        protected bool ObjectDelete(string name) => true;
        protected bool ObjectMove(string name, int pointIndex, long time, double price) => true;
        protected int ObjectsTotal() => 0;
        protected string ObjectName(int index) => "";
        protected int ObjectType(string name) => -1;
        protected string ObjectDescription(string name) => "";
    }
}
