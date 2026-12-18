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

using System;
using System.Globalization;
using System.Text;

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// A broad layer of MQL built-in functions, grown from what the collected MQL corpus actually calls (measured with
    /// the RunTest --batch mode). Pure functions (string, conversion, array) are implemented faithfully here; functions
    /// that need the market, the terminal, files or globals delegate to the environment where one exists and are marked
    /// NOT-WIRED stubs (a sensible default) where the environment method does not exist yet - those must be wired to
    /// real data before a backtest result is trusted, but they let the EA compile and smoke-run now.
    /// </summary>
    public abstract partial class MqlProgram
    {
        // ---- Predefined variables (more) -------------------------------------------------------------------------

        protected int _Digits => (int)Env.SymbolInfoInteger(Env.Symbol, MqlEnums.SYMBOL_DIGITS);
        protected double _Point => Env.SymbolInfoDouble(Env.Symbol, MqlEnums.SYMBOL_POINT);
        protected int _LastError => Env.GetLastError();
        protected bool _StopFlag => false;
        protected int _UninitReason => 0;
        protected static int _RandomSeed = 1;

        // ---- Number / time formatting and parsing (pure) ---------------------------------------------------------

        // MQL's cast-to-string, (string)x. MetaTrader shows a double with 8 digits after the point and a bool as
        // true/false; the emitter routes every string cast here so the overload is chosen by the operand's type.
        protected static string MqlStr(double v) => DoubleToString(v, 8);
        protected static string MqlStr(long v) => v.ToString(CultureInfo.InvariantCulture);
        protected static string MqlStr(int v) => v.ToString(CultureInfo.InvariantCulture);
        protected static string MqlStr(bool v) => v ? "true" : "false";
        protected static string MqlStr(string v) => v ?? "";
        protected static string MqlStr(object v) => System.Convert.ToString(v, CultureInfo.InvariantCulture) ?? "";

        protected static string DoubleToString(double value, int digits = 8)
        {
            if (digits < 0) return value.ToString("E" + Math.Min(16, -digits), CultureInfo.InvariantCulture);
            return value.ToString("F" + Math.Min(16, digits), CultureInfo.InvariantCulture);
        }

        protected static string IntegerToString(long value, int strLen = 0, ushort fillSymbol = (ushort)' ')
        {
            string s = value.ToString(CultureInfo.InvariantCulture);
            if (strLen > 0 && s.Length < strLen) s = new string((char)fillSymbol, strLen - s.Length) + s;
            return s;
        }

        protected static double StringToDouble(string value)
            => double.TryParse((value ?? "").Trim(), NumberStyles.Any, CultureInfo.InvariantCulture, out var d) ? d : 0.0;

        protected static long StringToInteger(string value)
            => long.TryParse((value ?? "").Trim(), NumberStyles.Any, CultureInfo.InvariantCulture, out var l) ? l : 0L;

        // MQL datetime is seconds since 1970-01-01 UTC.
        private static readonly DateTime Epoch = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc);
        protected static long StringToTime(string value)
            => DateTime.TryParse((value ?? "").Trim(), CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out var t)
               ? (long)(t - Epoch).TotalSeconds : 0L;

        protected static string TimeToString(long time, int mode = 1 /*TIME_DATE*/)
        {
            var dt = Epoch.AddSeconds(time);
            // TIME_DATE=1, TIME_MINUTES=2, TIME_SECONDS=4; MQL's default prints date and minutes.
            bool date = (mode & 1) != 0 || mode == 0;
            bool sec = (mode & 4) != 0;
            bool min = (mode & 2) != 0 || (!sec && !date) || (!sec && date && mode == 1 ? false : false);
            var sb = new StringBuilder();
            if (date) sb.Append(dt.ToString("yyyy.MM.dd", CultureInfo.InvariantCulture));
            if ((mode & 2) != 0 || (mode & 4) != 0 || mode == 1)
            {
                if ((mode & 2) != 0 || (mode & 4) != 0)
                {
                    if (sb.Length > 0) sb.Append(' ');
                    sb.Append(dt.ToString(sec ? "HH:mm:ss" : "HH:mm", CultureInfo.InvariantCulture));
                }
            }
            return sb.ToString();
        }

        protected static string CharToString(int symbol) => ((char)symbol).ToString();   // int accepts MQL uchar/ushort/int alike
        protected static string ShortToString(int symbol) => ((char)symbol).ToString();
        protected static ushort StringGetCharacter(string s, int pos) => (pos >= 0 && pos < (s?.Length ?? 0)) ? s[pos] : (ushort)0;
        protected static string ColorToString(int color, bool colorFormat = false) => color.ToString(CultureInfo.InvariantCulture);

        // ---- String functions (pure) -----------------------------------------------------------------------------

        protected static int StringLen(string s) => s?.Length ?? 0;
        protected static string StringSubstr(string s, int start, int count = -1)
        {
            if (s == null || start < 0 || start >= s.Length) return "";
            if (count < 0 || start + count > s.Length) return s.Substring(start);
            return s.Substring(start, count);
        }
        protected static int StringFind(string s, string match, int start = 0)
            => (s == null || match == null || start < 0 || start > s.Length) ? -1 : s.IndexOf(match, start, StringComparison.Ordinal);
        protected static int StringReplace(ref string s, string find, string replacement)
        {
            if (string.IsNullOrEmpty(s) || string.IsNullOrEmpty(find)) return -1;
            int count = 0, idx = 0;
            while ((idx = s.IndexOf(find, idx, StringComparison.Ordinal)) >= 0) { count++; idx += find.Length; }
            s = s.Replace(find, replacement ?? "");
            return count;
        }
        protected static int StringSplit(string s, ushort separator, ref string[] result)
        {
            result = (s ?? "").Split((char)separator);
            return result.Length;
        }
        protected static bool StringTrimLeft(ref string s) { string o = s; s = (s ?? "").TrimStart(); return s.Length != (o?.Length ?? 0); }
        protected static bool StringTrimRight(ref string s) { string o = s; s = (s ?? "").TrimEnd(); return s.Length != (o?.Length ?? 0); }
        protected static bool StringToUpper(ref string s) { s = (s ?? "").ToUpperInvariant(); return true; }
        protected static bool StringToLower(ref string s) { s = (s ?? "").ToLowerInvariant(); return true; }
        protected static bool StringSetCharacter(ref string s, int pos, int value)
        {
            if (s == null || pos < 0 || pos > s.Length) return false;
            var a = s.ToCharArray(); if (pos == a.Length) s += (char)value; else { a[pos] = (char)value; s = new string(a); }
            return true;
        }
        protected static string StringConcatenate(params object[] args)   // MQL5 returns the concatenation; no ref argument.
        { var sb = new StringBuilder(); foreach (var a in args) sb.Append(System.Convert.ToString(a, CultureInfo.InvariantCulture)); return sb.ToString(); }
        protected static int StringCompare(string s1, string s2, bool caseSensitive = true)
            => string.Compare(s1, s2, caseSensitive ? StringComparison.Ordinal : StringComparison.OrdinalIgnoreCase);

        // ---- Array functions (pure, generic) ---------------------------------------------------------------------

        protected static int ArrayResize<T>(ref T[] array, int newSize, int reserve = 0)
        {
            if (newSize < 0) return -1;
            if (array == null) array = new T[newSize];
            else if (array.Length != newSize) Array.Resize(ref array, newSize);
            return newSize;
        }
        protected static void ArrayInitialize(double[] array, double value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        protected static void ArrayInitialize(int[] array, int value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        protected static void ArrayInitialize(long[] array, long value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        protected static void ArrayInitialize(bool[] array, bool value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        protected static void ArrayInitialize(uint[] array, uint value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        protected static void ArrayInitialize(ulong[] array, ulong value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        protected static void ArrayInitialize(float[] array, float value) { if (array != null) for (int i = 0; i < array.Length; i++) array[i] = value; }
        // MQL arrays can have more than one dimension; ArrayInitialize fills every element whatever the rank.
        protected static void ArrayInitialize(double[,] array, double value)
        { if (array != null) for (int i = 0; i < array.GetLength(0); i++) for (int j = 0; j < array.GetLength(1); j++) array[i, j] = value; }
        protected static void ArrayInitialize(int[,] array, int value)
        { if (array != null) for (int i = 0; i < array.GetLength(0); i++) for (int j = 0; j < array.GetLength(1); j++) array[i, j] = value; }
        protected static void ArrayInitialize(long[,] array, long value)
        { if (array != null) for (int i = 0; i < array.GetLength(0); i++) for (int j = 0; j < array.GetLength(1); j++) array[i, j] = value; }
        protected static void ArrayFill(double[] array, int start, int count, double value)
        { if (array != null) for (int i = start; i < start + count && i < array.Length; i++) array[i] = value; }
        protected static int ArrayCopy<T>(T[] dst, T[] src, int dstStart = 0, int srcStart = 0, int count = -1)
        {
            if (dst == null || src == null) return 0;
            if (count < 0 || srcStart + count > src.Length) count = src.Length - srcStart;
            int n = 0;
            for (int i = 0; i < count && dstStart + i < dst.Length && srcStart + i < src.Length; i++) { dst[dstStart + i] = src[srcStart + i]; n++; }
            return n;
        }
        protected static bool ArrayReverse<T>(T[] array, int start = 0, int count = -1)
        {
            if (array == null) return false;
            if (count < 0 || start + count > array.Length) count = array.Length - start;
            Array.Reverse(array, start, count); return true;
        }
        // MQL's ArrayMaximum/ArrayMinimum take any numeric array (double, int, long, ...), so make them generic over
        // IComparable<T> rather than double[] only; an int[] period buffer is a common argument (CS1503 otherwise).
        protected static int ArrayMaximum<T>(T[] array, int start = 0, int count = -1) where T : IComparable<T>
        {
            if (array == null || array.Length == 0) return -1;
            if (count < 0 || start + count > array.Length) count = array.Length - start;
            int best = start; for (int i = start; i < start + count; i++) if (array[i].CompareTo(array[best]) > 0) best = i; return best;
        }
        protected static int ArrayMinimum<T>(T[] array, int start = 0, int count = -1) where T : IComparable<T>
        {
            if (array == null || array.Length == 0) return -1;
            if (count < 0 || start + count > array.Length) count = array.Length - start;
            int best = start; for (int i = start; i < start + count; i++) if (array[i].CompareTo(array[best]) < 0) best = i; return best;
        }
        protected static bool ArrayGetAsSeries<T>(T[] array) => IsSeries(array);

        // ---- Series / market / terminal info (delegates where possible, else NOT-WIRED stub) ---------------------

        protected long SeriesInfoInteger(string symbol, int period, int propId)
        {
            long v = 0; Env.SeriesInfoInteger(symbol, period, propId, ref v); return v;
        }
        protected bool SeriesInfoInteger(string symbol, int period, int propId, ref long value)
            => Env.SeriesInfoInteger(symbol, period, propId, ref value);
        protected double SeriesInfoDouble(string symbol, int period, int propId) => 0.0;   // NOT-WIRED
        protected string SymbolInfoString(string symbol, int propId) { string v = ""; Env.SymbolInfoString(symbol, propId, ref v); return v; }
        protected bool SymbolInfoString(string symbol, int propId, ref string value) => Env.SymbolInfoString(symbol, propId, ref value);
        protected bool SymbolSelect(string symbol, bool select) => true;                    // NOT-WIRED
        protected int SymbolsTotal(bool selected) => 1;                                      // only the run's symbol
        protected string SymbolName(int pos, bool selected) => Env.Symbol;
        protected bool SymbolExist(string name, ref bool isCustom) { isCustom = false; return name == Env.Symbol; }
        protected bool SymbolIsSynchronized(string symbol) => true;                         // NOT-WIRED
        protected long MQLInfoInteger(int propId) => Env.MqlInfoInteger(propId);
        protected string MQLInfoString(int propId) => Env.MqlInfoString(propId);
        protected string TerminalInfoString(int propId) => Env.TerminalInfoString(propId);
        protected double TerminalInfoDouble(int propId) => 0.0;                             // NOT-WIRED

        // MQL4 MarketInfo: a single accessor over the symbol properties. NOT-WIRED beyond the common quote fields.
        protected double MarketInfo(string symbol, int type) => type switch
        {
            9 /*MODE_BID*/ => Env.SymbolInfoDouble(symbol, MqlEnums.SYMBOL_BID),
            10 /*MODE_ASK*/ => Env.SymbolInfoDouble(symbol, MqlEnums.SYMBOL_ASK),
            11 /*MODE_POINT*/ => Env.SymbolInfoDouble(symbol, MqlEnums.SYMBOL_POINT),
            12 /*MODE_DIGITS*/ => Env.SymbolInfoInteger(symbol, MqlEnums.SYMBOL_DIGITS),
            _ => 0.0,
        };

        // ---- Timer / terminal / notification events (NOT-WIRED stubs) --------------------------------------------

        protected static int GetTickCount() => Environment.TickCount;
        protected static long GetTickCount64() => Environment.TickCount64;
        protected static long GetMicrosecondCount() => DateTime.UtcNow.Ticks / 10;
        protected static void Sleep(int milliseconds) { }
        protected bool EventSetTimer(int seconds) => true;                                  // NOT-WIRED (no timer in backtest)
        protected bool EventSetMillisecondTimer(int milliseconds) => true;                  // NOT-WIRED
        protected void EventKillTimer() { }
        protected void Alert(params object[] arguments) => Env.Print("Alert: " + Concat(arguments));
        protected int MessageBox(string text, string caption = null, int flags = 0) => 1;   // NOT-WIRED (IDOK)
        protected bool SendNotification(string text) => false;                              // NOT-WIRED
        protected bool SendMail(string subject, string body) => false;                      // NOT-WIRED
        protected bool PlaySound(string filename) => true;                                  // NOT-WIRED
        protected void ExpertRemove() { }                                                   // NOT-WIRED
        protected long TimeLocal() => Env.TimeCurrent();
        protected long TimeGMT() => Env.TimeCurrent();
        protected long TimeTradeServer() => Env.TimeCurrent();
        protected long TimeCurrent(ref MqlDateTime dt) { long t = Env.TimeCurrent(); TimeToStruct(t, ref dt); return t; }
        protected long TimeLocal(ref MqlDateTime dt) { long t = Env.TimeCurrent(); TimeToStruct(t, ref dt); return t; }
        protected long TimeGMT(ref MqlDateTime dt) { long t = Env.TimeCurrent(); TimeToStruct(t, ref dt); return t; }
        protected long TimeTradeServer(ref MqlDateTime dt) { long t = Env.TimeCurrent(); TimeToStruct(t, ref dt); return t; }
        protected int TimeGMTOffset() => 0;
        protected int TimeDaylightSavings() => 0;

        // ---- Global variables of the terminal (NOT-WIRED stubs) --------------------------------------------------

        protected double GlobalVariableGet(string name) => 0.0;
        protected bool GlobalVariableGet(string name, ref double value) => false;
        protected long GlobalVariableSet(string name, double value) => 0;
        protected bool GlobalVariableCheck(string name) => false;
        protected bool GlobalVariableDel(string name) => false;
        protected long GlobalVariableTime(string name) => 0;
        protected int GlobalVariablesTotal() => 0;
        protected bool GlobalVariableSetOnCondition(string name, double value, double checkValue) => false;

        // ---- File I/O (NOT-WIRED stubs: a closed handle, no data) ------------------------------------------------

        protected int FileOpen(string fileName, int flags, ushort delimiter = (ushort)';', uint codepage = 0) => -1;
        protected void FileClose(int handle) { }
        protected uint FileWrite(int handle, params object[] args) => 0;
        protected uint FileWriteString(int handle, string text, int length = -1) => 0;
        protected string FileReadString(int handle, int length = -1) => "";
        protected double FileReadNumber(int handle) => 0.0;
        protected bool FileIsEnding(int handle) => true;
        protected bool FileIsExist(string fileName, int commonFlag = 0) => false;
        protected bool FileDelete(string fileName, int commonFlag = 0) => false;
        protected ulong FileSeek(int handle, long offset, int origin) => 0;
        protected void FileFlush(int handle) { }
        protected ulong FileSize(int handle) => 0;
        protected ulong FileTell(int handle) => 0;
        protected bool FileMove(string src, int srcFlag, string dst, int dstFlag) => false;
        protected bool FileCopy(string src, int srcFlag, string dst, int dstFlag) => false;
        protected long FileFindFirst(string filter, ref string returnedName, int commonFlag = 0) { returnedName = ""; return -1; }
        protected bool FileFindNext(long handle, ref string returnedName) { returnedName = ""; return false; }
        protected void FileFindClose(long handle) { }
        protected bool FolderCreate(string folder, int commonFlag = 0) => false;
        protected bool FolderDelete(string folder, int commonFlag = 0) => false;
        protected bool FolderClean(string folder, int commonFlag = 0) => false;
        protected int FileReadInteger(int handle, int size = 4) => 0;
        protected long FileReadLong(int handle) => 0;
        protected double FileReadDouble(int handle) => 0.0;
        protected float FileReadFloat(int handle) => 0f;
        protected bool FileReadBool(int handle) => false;
        protected long FileReadDatetime(int handle) => 0;

        // ---- Sockets (NOT-WIRED stubs: no connection) -----------------------------------------------------------
        protected int SocketCreate(int flags = 0) => -1;
        protected void SocketClose(int socket) { }
        protected bool SocketConnect(int socket, string server, uint port, uint timeout) => false;
        protected bool SocketIsConnected(int socket) => false;
        protected uint SocketIsReadable(int socket) => 0;
        protected bool SocketIsWritable(int socket) => false;
        protected bool SocketTimeouts(int socket, uint timeoutSend, uint timeoutReceive) => false;
        protected int SocketSend(int socket, byte[] buffer, uint size) => -1;
        protected int SocketRead(int socket, ref byte[] buffer, uint maxLen, uint timeout) => -1;

        // ---- Misc built-ins some EAs reach for (NOT-WIRED) ------------------------------------------------------
        protected int CopyTicks(string symbol, ref MqlTick[] ticks, uint flags, ulong fromMsc, uint count) => -1;
        protected int CopyTicksRange(string symbol, ref MqlTick[] ticks, uint flags, ulong fromMsc, ulong toMsc) => -1;
        protected int ArrayCopyRates(System.Array dest, string symbol = "", int timeframe = 0) => -1;
        protected bool ArrayIsDynamic(System.Array array) => true;
        protected bool ArrayIsSeries(System.Array array) => IsSeries(array);
        protected bool SymbolInfoMarginRate(string symbol, int orderType, ref double initialMargin, ref double maintenanceMargin) { initialMargin = 0; maintenanceMargin = 0; return false; }
        protected double ObjectGetValueByTime(long chartId, string name, long time, int lineId = 0) => 0.0;
        protected double ObjectGetValueByShift(long chartId, string name, int shift) => 0.0;
        protected void SetIndexArrow(int index, int code) { }
        protected void TesterHideIndicators(bool hide) { }
        protected double AccountFreeMarginCheck(string symbol, int cmd, double volume) => 0.0;
        protected void GlobalVariablesFlush() { }

        // ---- Custom indicator plotting setup (NOT-WIRED: an EA under test does not draw) -------------------------

        protected bool SetIndexBuffer(int index, double[] buffer, int type = 0) => true;
        protected void SetIndexStyle(int index, int type, int style = -1, int width = -1, int clr = 0) { }
        protected void SetIndexLabel(int index, string text) { }
        protected void SetIndexShift(int index, int shift) { }
        protected void SetIndexDrawBegin(int index, int begin) { }
        protected void SetIndexEmptyValue(int index, double value) { }
        protected void SetLevelValue(int level, double value) { }
        protected void IndicatorShortName(string name) { }
        protected void IndicatorDigits(int digits) { }
        protected void IndicatorBuffers(int count) { }
        protected bool IndicatorSetString(int propId, string value) => true;
        protected bool IndicatorSetInteger(int propId, int value) => true;
        protected bool IndicatorSetDouble(int propId, double value) => true;
        protected bool IndicatorSetString(int propId, int modifier, string value) => true;
        protected bool IndicatorSetInteger(int propId, int modifier, int value) => true;
        protected bool IndicatorSetDouble(int propId, int modifier, double value) => true;

        // Chart API - NOT-WIRED (no chart in a headless backtest). The current chart's id is 0.
        protected long ChartID() => 0;
        protected bool ChartRedraw(object chartId = null) => true;
        protected bool ChartIndicatorDelete(object chartId, int subWindow, string indicatorShortname) => true;
        protected bool ChartIndicatorAdd(object chartId, int subWindow, int indicatorHandle) => true;
        protected int ChartIndicatorsTotal(object chartId, int subWindow) => 0;
        protected string ChartIndicatorName(object chartId, int subWindow, int index) => "";
        protected long ChartPeriod(object chartId = null) => _Period;
        protected string ChartSymbol(object chartId = null) => Env.Symbol;
        protected bool ChartSetInteger(object chartId, int propId, long value) => true;
        protected bool ChartSetInteger(object chartId, int propId, int subWindow, long value) => true;
        protected bool ChartSetInteger(object chartId, int propId, bool value) => true;
        protected bool ChartSetDouble(object chartId, int propId, double value) => true;
        protected bool ChartSetString(object chartId, int propId, string value) => true;
        protected long ChartGetInteger(object chartId, int propId, int subWindow = 0) => 0;
        protected double ChartGetDouble(object chartId, int propId, int subWindow = 0) => 0.0;
        protected string ChartGetString(object chartId, int propId) => "";
        protected bool ChartApplyTemplate(object chartId, string filename) => true;
        protected bool ChartNavigate(object chartId, int position, int shift = 0) => true;
        protected long ChartOpen(string symbol, int period) => 0;
        protected bool ChartClose(object chartId = null) => true;
        protected bool ChartSetSymbolPeriod(object chartId, string symbol, int period) => true;
        protected int ChartWindowFind() => 0;
        protected long ChartFirst() => 0;
        protected long ChartNext(object chartId) => -1;
        protected int ChartWindowOnDropped() => 0;
        protected double ChartPriceOnDropped() => 0.0;
        protected long ChartTimeOnDropped() => 0;
        protected bool PlotIndexSetInteger(int plotIndex, int propId, int value) => true;
        protected bool PlotIndexSetString(int plotIndex, int propId, string value) => true;
        protected bool PlotIndexSetDouble(int plotIndex, int propId, double value) => true;

        // ---- Timeseries copy helpers (NOT-WIRED: resize the buffer and report the count) -------------------------
        private static int CopyFill(ref double[] buffer, int count)
        { if (count > 0) System.Array.Resize(ref buffer, count); return count; }
        private static int CopyFill(ref long[] buffer, int count)
        { if (count > 0) System.Array.Resize(ref buffer, count); return count; }

        protected int CopyClose(string symbol, int period, int startPos, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyClose(string symbol, int period, long startTime, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyOpen(string symbol, int period, int startPos, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyOpen(string symbol, int period, long startTime, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyHigh(string symbol, int period, int startPos, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyHigh(string symbol, int period, long startTime, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyLow(string symbol, int period, int startPos, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyLow(string symbol, int period, long startTime, int count, ref double[] buffer) => CopyFill(ref buffer, count);
        protected int CopyTickVolume(string symbol, int period, int startPos, int count, ref long[] buffer) => CopyFill(ref buffer, count);
        protected int CopyTickVolume(string symbol, int period, long startTime, int count, ref long[] buffer) => CopyFill(ref buffer, count);
        protected int CopyRealVolume(string symbol, int period, int startPos, int count, ref long[] buffer) => CopyFill(ref buffer, count);
        protected int CopyRealVolume(string symbol, int period, long startTime, int count, ref long[] buffer) => CopyFill(ref buffer, count);
        protected int CopySpread(string symbol, int period, int startPos, int count, ref int[] buffer)
        { if (count > 0) System.Array.Resize(ref buffer, count); return count; }
        protected int CopySpread(string symbol, int period, long startTime, int count, ref int[] buffer)
        { if (count > 0) System.Array.Resize(ref buffer, count); return count; }
        protected int CopyTime(string symbol, int period, int startPos, int count, ref long[] buffer) => CopyFill(ref buffer, count);
        protected int CopyTime(string symbol, int period, long startTime, int count, ref long[] buffer) => CopyFill(ref buffer, count);

        protected static bool ArrayRemove<T>(ref T[] array, int start, int count = MqlEnums.WHOLE_ARRAY)
        {
            if (array == null || start < 0 || start >= array.Length) return false;
            int n = count < 0 ? array.Length - start : System.Math.Min(count, array.Length - start);
            var result = new T[array.Length - n];
            System.Array.Copy(array, 0, result, 0, start);
            System.Array.Copy(array, start + n, result, start, array.Length - start - n);
            array = result;
            return true;
        }

        // ---- Symbol session / latest-tick info (NOT-WIRED where no environment method exists) --------------------
        protected bool SymbolInfoTick(string symbol, ref MqlTick tick)
        { tick = default; tick.bid = Env.SymbolInfoDouble(symbol, MqlEnums.SYMBOL_BID); tick.ask = Env.SymbolInfoDouble(symbol, MqlEnums.SYMBOL_ASK); tick.last = tick.bid; tick.time = Env.TimeCurrent(); return true; }
        protected bool SymbolInfoSessionTrade(string symbol, int dayOfWeek, int sessionIndex, ref long from, ref long to)
        { from = 0; to = 0; return false; }
        protected bool SymbolInfoSessionQuote(string symbol, int dayOfWeek, int sessionIndex, ref long from, ref long to)
        { from = 0; to = 0; return false; }

        // ---- Order selection (NOT-WIRED: no broker state yet; the position selectors live in MqlProgram.cs) ------
        protected int OrdersTotal() => 0;
        protected long OrderGetTicket(int index) => 0;
        protected bool PositionSelectByTicket(long ticket) => false;
        protected bool OrderSelect(long ticket) => false;
        protected long OrderGetInteger(int propId) => 0;
        protected double OrderGetDouble(int propId) => 0.0;
        protected string OrderGetString(int propId) => "";

        // ---- Trade history (MQL5) -------------------------------------------------------------------------------
        // The deal-history selectors live in MqlProgram.cs (they delegate to the environment); these are the rest,
        // NOT-WIRED until a history is kept (so selection reports empty but every history EA compiles).
        protected bool HistorySelectByPosition(long positionId) => false;
        protected bool HistoryDealSelect(long ticket) => false;
        protected int HistoryOrdersTotal() => 0;
        protected long HistoryOrderGetTicket(int index) => 0;
        protected bool HistoryOrderSelect(long ticket) => false;
        protected long HistoryOrderGetInteger(long ticket, int propId) => 0;
        protected double HistoryOrderGetDouble(long ticket, int propId) => 0.0;
        protected string HistoryOrderGetString(long ticket, int propId) => "";

        // ---- Chart object API (NOT-WIRED: charts are a stub, like NinjaTrader's drawing in the NinjaShim) --------
        protected bool ObjectCreate(object chartId, string name, int type, int subWindow, long time1, double price1,
            long time2 = 0, double price2 = 0, long time3 = 0, double price3 = 0) => true;
        protected bool ObjectDelete(object chartId, string name) => true;
        protected int ObjectsDeleteAll(object chartId, int subWindow = -1, int type = -1) => 0;
        protected int ObjectsDeleteAll(object chartId, string prefix, int subWindow = -1, int type = -1) => 0;
        protected bool ObjectSetInteger(object chartId, string name, int propId, long value) => true;
        protected bool ObjectSetInteger(object chartId, string name, int propId, int modifier, long value) => true;
        // MQL passes a bool for a boolean object property (OBJPROP_STATE/SELECTED/...); bool is a number there.
        protected bool ObjectSetInteger(object chartId, string name, int propId, bool value) => true;
        protected bool ObjectSetDouble(object chartId, string name, int propId, double value) => true;
        protected bool ObjectSetString(object chartId, string name, int propId, string value) => true;
        protected long ObjectGetInteger(object chartId, string name, int propId, int modifier = 0) => 0;
        protected double ObjectGetDouble(object chartId, string name, int propId, int modifier = 0) => 0.0;
        protected string ObjectGetString(object chartId, string name, int propId, int modifier = 0) => "";
        protected bool ObjectMove(object chartId, string name, int pointIndex, long time, double price) => true;
        protected int ObjectFind(object chartId, string name) => -1;
        protected string ObjectName(object chartId, int index, int subWindow = -1, int type = -1) => "";
        protected int ObjectsTotal(object chartId, int subWindow = -1, int type = -1) => 0;

        // ---- Account / tester / misc built-ins ------------------------------------------------------------------
        protected string AccountInfoString(int propId) => "";   // NOT-WIRED: ACCOUNT_NAME/COMPANY/CURRENCY/SERVER
        protected long FileGetInteger(int handle, int propId, bool common = false) => 0;   // NOT-WIRED file property
        // NOT-WIRED: no outbound HTTP in a backtest. Returns -1 (request failed), as MetaTrader does without a
        // whitelisted URL, so an EA's error path runs.
        protected int WebRequest(string method, string url, string headers, int timeout, ref int[] data, ref int[] result, ref string resultHeaders)
        { result = System.Array.Empty<int>(); resultHeaders = ""; return -1; }
        protected double TesterStatistics(int statId) => 0.0;
        protected static void ArrayFree<T>(ref T[] array) => array = System.Array.Empty<T>();
        protected int Digits() => _Digits;
        protected double Point() => _Point;
        protected void ResetLastError() { }   // NOT-WIRED: the environment owns the last-error state (GetLastError)
        protected bool RefreshRates() => true;   // MQL4: refresh predefined vars; they are always current here
        protected void HideTestIndicators(bool hide) { }   // MQL4 tester cosmetic, NOT-WIRED

        // The C-library math names MQL accepts as aliases of the Math* functions.
        protected static double fabs(double x) => System.Math.Abs(x);
        protected static double pow(double b, double e) => System.Math.Pow(b, e);
        protected static double sqrt(double x) => System.Math.Sqrt(x);
        protected static double log(double x) => System.Math.Log(x);
        protected static double log10(double x) => System.Math.Log10(x);
        protected static double exp(double x) => System.Math.Exp(x);
        protected static double sin(double x) => System.Math.Sin(x);
        protected static double cos(double x) => System.Math.Cos(x);
        protected static double tan(double x) => System.Math.Tan(x);
        protected static double asin(double x) => System.Math.Asin(x);
        protected static double acos(double x) => System.Math.Acos(x);
        protected static double atan(double x) => System.Math.Atan(x);
        protected static double atan2(double y, double x) => System.Math.Atan2(y, x);
        protected static double ceil(double x) => System.Math.Ceiling(x);
        protected static double floor(double x) => System.Math.Floor(x);
        protected static double round(double x) => System.Math.Round(x);
        protected static double fmod(double a, double b) => a % b;
        protected static double fmin(double a, double b) => System.Math.Min(a, b);
        protected static double fmax(double a, double b) => System.Math.Max(a, b);
        protected long MQL5InfoInteger(int propId) => MQLInfoInteger(propId);   // pre-build-600 alias
        protected string MQL5InfoString(int propId) => MQLInfoString(propId);
        protected int GlobalVariablesDeleteAll(string prefix = "", long limitTime = 0) => 0;
        protected string GlobalVariableName(int index) => "";

        // String <-> char array (NOT-WIRED character conversion; the codepage is ignored for now).
        protected int StringToCharArray(string text, ref int[] array, int start = 0, int count = -1, int codepage = MqlEnums.CP_ACP)
        {
            text ??= "";
            int n = count < 0 ? text.Length + 1 : count;
            array = new int[n];
            for (int i = 0; i < text.Length && i < n; i++) array[i] = text[i];
            return n;
        }
        protected string CharArrayToString(int[] array, int start = 0, int count = -1, int codepage = MqlEnums.CP_ACP)
        {
            if (array == null) return "";
            int end = count < 0 ? array.Length : System.Math.Min(start + count, array.Length);
            var sb = new StringBuilder();
            for (int i = start; i < end; i++) { if (array[i] == 0) break; sb.Append((char)array[i]); }
            return sb.ToString();
        }
        protected static T GetPointer<T>(T obj) => obj;   // MQL pointers are object references; C# needs no wrapper
        protected static void MathSrand(int seed) => _randField = new System.Random(seed);

        // MQL4 predefined quote variables (the current symbol's best bid/ask).
        protected double Ask => Env.SymbolInfoDouble(Env.Symbol, MqlEnums.SYMBOL_ASK);
        protected double Bid => Env.SymbolInfoDouble(Env.Symbol, MqlEnums.SYMBOL_BID);

        // The two-argument position getters that return the value through an out variable and a bool (the symbol-info
        // ref overloads already live in MqlProgram.cs).
        protected bool PositionGetDouble(int propId, ref double value) { value = Env.PositionGetDouble(propId); return true; }
        protected bool PositionGetInteger(int propId, ref long value) { value = Env.PositionGetInteger(propId); return true; }

        // ---- ZeroMemory: MQL fills a variable with zeroes ------------------------------------------------------
        protected static void ZeroMemory<T>(ref T variable) => variable = default;

        // ---- Low-level trade API (NOT-WIRED: reports success, no broker yet) -------------------------------------

        protected bool OrderSend(ref MqlTradeRequest request, ref MqlTradeResult result)
        { result = default; result.retcode = MqlEnums.TRADE_RETCODE_DONE; result.volume = request.volume; result.price = request.price; return true; }
        protected bool OrderSendAsync(ref MqlTradeRequest request, ref MqlTradeResult result)
        { result = default; result.retcode = MqlEnums.TRADE_RETCODE_PLACED; return true; }
        protected bool OrderCheck(ref MqlTradeRequest request, ref MqlTradeCheckResult result)
        { result = default; result.retcode = 0; result.balance = Env.AccountInfoDouble(MqlEnums.ACCOUNT_BALANCE); return true; }
        protected bool OrderCalcProfit(int action, string symbol, double volume, double priceOpen, double priceClose, ref double profit)
        { profit = 0.0; return true; }

        // ---- Predefined macros and misc (NOT-WIRED defaults; the real preprocessor fills __FUNCTION__ etc.) -------

        protected string __FUNCTION__ => "";
        protected string __FUNCSIG__ => "";
        protected int __LINE__ => 0;
        protected static string __FILE__ => "";
        protected static string __PATH__ => "";
        protected static int __MQL5BUILD__ => 0;
        protected static int __MQLBUILD__ => 0;
        protected static string EnumToString(long value) => value.ToString(CultureInfo.InvariantCulture);
        protected static bool IsStopped() => false;

        // ---- Technical indicator handles ------------------------------------------------------------------------
        // MQL5 iXxx() return an int handle; the measured ones delegate to the environment, the rest are NOT-WIRED
        // handles for now (the EA compiles and smoke-runs; the real Lean indicator binding comes with the backtest).
        private static int _indSeq = 1000;
        private static int NewHandle() => System.Threading.Interlocked.Increment(ref _indSeq);

        protected int iATR(string symbol, int period, int maPeriod) => Env.AtrHandle(symbol, period, maPeriod);
        protected int iSAR(string symbol, int period, double step, double maximum) => NewHandle();
        protected int iADX(string symbol, int period, int maPeriod) => NewHandle();
        protected int iADXWilder(string symbol, int period, int maPeriod) => NewHandle();
        protected int iBands(string symbol, int period, int maPeriod, int shift, double deviation, int appliedPrice) =>
            Env.BandsHandle(symbol, period, maPeriod, shift, deviation, appliedPrice);
        protected int iStdDev(string symbol, int period, int maPeriod, int maShift, int maMethod, int appliedPrice) => NewHandle();
        protected int iAC(string symbol, int period) => NewHandle();
        protected int iAD(string symbol, int period, int appliedVolume) => NewHandle();
        protected int iAO(string symbol, int period) => NewHandle();
        protected int iBearsPower(string symbol, int period, int maPeriod) => NewHandle();
        protected int iBullsPower(string symbol, int period, int maPeriod) => NewHandle();
        protected int iChaikin(string symbol, int period, int fastMa, int slowMa, int maMethod, int appliedVolume) => NewHandle();
        protected int iDEMA(string symbol, int period, int maPeriod, int maShift, int appliedPrice) => NewHandle();
        protected int iDeMarker(string symbol, int period, int maPeriod) => NewHandle();
        protected int iEnvelopes(string symbol, int period, int maPeriod, int maShift, int maMethod, int appliedPrice, double deviation) => NewHandle();
        protected int iForce(string symbol, int period, int maPeriod, int maMethod, int appliedVolume) => NewHandle();
        protected int iFractals(string symbol, int period) => NewHandle();
        protected int iGator(string symbol, int period, int jawPeriod, int jawShift, int teethPeriod, int teethShift, int lipsPeriod, int lipsShift, int maMethod, int appliedPrice) => NewHandle();
        protected int iAlligator(string symbol, int period, int jawPeriod, int jawShift, int teethPeriod, int teethShift, int lipsPeriod, int lipsShift, int maMethod, int appliedPrice) => NewHandle();
        protected int iIchimoku(string symbol, int period, int tenkanSen, int kijunSen, int senkouSpanB) => NewHandle();
        protected int iMomentum(string symbol, int period, int momPeriod, int appliedPrice) => NewHandle();
        protected int iOBV(string symbol, int period, int appliedVolume) => NewHandle();
        protected int iOsMA(string symbol, int period, int fastEma, int slowEma, int signalPeriod, int appliedPrice) => NewHandle();
        protected int iRVI(string symbol, int period, int maPeriod) => NewHandle();
        protected int iTEMA(string symbol, int period, int maPeriod, int maShift, int appliedPrice) => NewHandle();
        protected int iTriX(string symbol, int period, int maPeriod, int appliedPrice) => NewHandle();
        protected int iVIDyA(string symbol, int period, int cmoPeriod, int emaPeriod, int maShift, int appliedPrice) => NewHandle();
        protected int iAMA(string symbol, int period, int amaPeriod, int fastMaPeriod, int slowMaPeriod, int maShift, int appliedPrice) => NewHandle();
        protected int iFrAMA(string symbol, int period, int maPeriod, int maShift, int appliedPrice) => NewHandle();
        protected int iWPR(string symbol, int period, int calcPeriod) => NewHandle();
        protected int iVolumes(string symbol, int period, int appliedVolume) => NewHandle();
        protected int iCustom(string symbol, int period, string name, params object[] args) => NewHandle();
    }
}
