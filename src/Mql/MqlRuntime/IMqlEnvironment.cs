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
    /// The world an EA runs in: the chart symbol and period, server time, market quotes, bars, indicators, the
    /// account, the trade history and the positions, plus logging and the trade operations. A host implements it - the
    /// Lean host (on tick data, with the broker emulator) for a real backtest, and a simple in-memory host for the run
    /// test. Every <see cref="MqlProgram"/> built-in that touches the market or the broker goes through here, so the
    /// emitted EA code and the standard-library classes never talk to Lean directly. It grows as the corpus needs more
    /// built-ins. Enum-valued arguments are plain <c>int</c> (MQL enums are ints); the MQL <c>ulong</c> handles
    /// (tickets, magic numbers) are carried as <c>long</c> to match the emitter's integer mapping.
    /// </summary>
    public interface IMqlEnvironment
    {
        string Symbol { get; }
        int Period { get; }

        /// <summary>Current server time as a MetaTrader datetime (seconds since 1970-01-01 UTC).</summary>
        long TimeCurrent();

        void Print(string message);
        void Comment(string message);

        // ---- Symbol -----------------------------------------------------------------------------------------------
        double SymbolInfoDouble(string symbol, int property);
        long SymbolInfoInteger(string symbol, int property);

        // ---- Bars and indicators ----------------------------------------------------------------------------------
        // CopyRates/CopyBuffer take the destination by ref: MQL resizes the target array to the copied count.
        int Bars(string symbol, int period);
        int CopyRates(string symbol, int period, int start, int count, ref MqlRates[] destination);
        int CopyRates(string symbol, int period, long startTime, long stopTime, ref MqlRates[] destination);
        int CopyBuffer(int handle, int bufferNum, int start, int count, ref double[] destination);
        int BarsCalculated(int handle);
        int MovingAverageHandle(string symbol, int period, int maPeriod, int maShift, int method, int appliedPrice);
        int MacdHandle(string symbol, int period, int fastEma, int slowEma, int signalPeriod, int appliedPrice);
        int RsiHandle(string symbol, int period, int maPeriod, int appliedPrice);
        int CciHandle(string symbol, int period, int maPeriod, int appliedPrice);
        int MfiHandle(string symbol, int period, int maPeriod, int volumeType);
        int StochasticHandle(string symbol, int period, int kPeriod, int dPeriod, int slowing, int method, int priceField);
        int BandsHandle(string symbol, int period, int maPeriod, int bandsShift, double deviation, int appliedPrice);
        int AtrHandle(string symbol, int period, int maPeriod);
        // Direct series access (iOpen/iHigh/iLow/iClose/iTime/iVolume) by shift.
        double SeriesDouble(string symbol, int period, int field, int shift);
        long SeriesTime(string symbol, int period, int shift);
        bool SeriesInfoInteger(string symbol, int period, int propId, ref long value);
        int PeriodSeconds(int period);
        int GetLastError();

        // ---- Account and terminal ---------------------------------------------------------------------------------
        double AccountInfoDouble(int property);
        long AccountInfoInteger(int property);
        long TerminalInfoInteger(int property);
        string TerminalInfoString(int property);
        long MqlInfoInteger(int propId);
        string MqlInfoString(int propId);
        bool SymbolInfoString(string symbol, int propId, ref string value);
        double OrderCalcMargin(int orderType, string symbol, double volume, double price);

        // ---- Trade history ----------------------------------------------------------------------------------------
        bool HistorySelect(long from, long to);
        int HistoryDealsTotal();
        long HistoryDealGetTicket(int index);
        string HistoryDealGetString(long ticket, int property);
        long HistoryDealGetInteger(long ticket, int property);
        double HistoryDealGetDouble(long ticket, int property);

        // ---- Positions --------------------------------------------------------------------------------------------
        int PositionsTotal();
        bool PositionSelect(string symbol);
        string PositionGetSymbol(int index);
        long PositionGetInteger(int property);
        double PositionGetDouble(int property);
        string PositionGetString(int property);
        long PositionGetTicket(int index);

        // ---- Trade operations (used by CTrade and the order built-ins) --------------------------------------------
        bool PositionOpen(string symbol, int orderType, double volume, double price,
            double sl, double tp, long magic, string comment);
        bool PositionClose(string symbol, long deviation, long magic);
        bool PositionCloseByTicket(long ticket, long deviation);
        bool PositionModify(string symbol, double sl, double tp, long magic);
        bool PositionModifyByTicket(long ticket, double sl, double tp);
    }
}
