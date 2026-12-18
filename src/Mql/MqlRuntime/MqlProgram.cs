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
    /// The base class every generated EA derives from. The code generator emits the EA's globals as fields, its
    /// functions as methods and its event handlers as methods with their MQL names (OnInit/OnTick/...), then overrides
    /// the matching <c>Dispatch*</c> hook so the host can invoke a handler whatever its MQL return type is (OnInit may
    /// be <c>int</c> or <c>void</c>). The built-in functions and predefined variables an EA uses are protected members
    /// here, resolved against the <see cref="IMqlEnvironment"/> the host attaches; the generated C# names them exactly
    /// as MQL does (Print, SymbolInfoDouble, _Symbol), and a built-in with no member here is a C# compile error mapped
    /// back to the MQL line - that is how an unsupported built-in is reported, the Pine way.
    /// </summary>
    public abstract partial class MqlProgram
    {
        /// <summary>The world for the current run: the ambient context the host set. Every built-in reads it here, so
        /// an EA's own helper classes - which derive from this base but are never attached - reach the market and the
        /// broker exactly as the EA class does.</summary>
        protected IMqlEnvironment Env => MqlRuntimeContext.Current;

        /// <summary>The host attaches the world before the first event; it becomes the ambient context every generated
        /// class reads (the EA class and the EA's own helper classes alike).</summary>
        public void Attach(IMqlEnvironment environment) => MqlRuntimeContext.Current = environment;

        // ---- Event dispatch: the emitter overrides the hooks for the handlers the EA defines ---------------------

        /// <summary>Runs OnInit and returns its retcode (INIT_SUCCEEDED when the handler is <c>void</c> or absent).</summary>
        public virtual int DispatchInit() => MqlConstants.INIT_SUCCEEDED;
        public virtual void DispatchTick() { }
        public virtual void DispatchDeinit(int reason) { }
        public virtual void DispatchTimer() { }

        // ---- Predefined variables --------------------------------------------------------------------------------

        protected string _Symbol => Env.Symbol;
        protected int _Period => Env.Period;

        // ---- Built-in functions (starter subset; grows with the corpus) ------------------------------------------
        // Enum-valued arguments are int (MQL enums are ints); ulong handles (tickets, magic) are long.

        protected void Print(params object[] arguments) => Env.Print(Concat(arguments));
        protected void Comment(params object[] arguments) => Env.Comment(Concat(arguments));

        protected long TimeCurrent() => Env.TimeCurrent();

        protected string Symbol() => Env.Symbol;
        protected int Period() => Env.Period;

        protected double SymbolInfoDouble(string symbol, int property) => Env.SymbolInfoDouble(symbol, property);
        protected long SymbolInfoInteger(string symbol, int property) => Env.SymbolInfoInteger(symbol, property);

        // The by-reference output forms (MQL's `&` third argument): return false on a failure, true otherwise.
        protected bool SymbolInfoDouble(string symbol, int property, ref double value)
        {
            value = Env.SymbolInfoDouble(symbol, property);
            return true;
        }
        protected bool SymbolInfoInteger(string symbol, int property, ref long value)
        {
            value = Env.SymbolInfoInteger(symbol, property);
            return true;
        }

        // ---- Bars and indicators ---------------------------------------------------------------------------------

        protected int Bars(string symbol, int period) => Env.Bars(symbol, period);
        // MQL4 predefined variable Bars = the bar count of the current chart. C# cannot have a property and a method of
        // the same name, so the emitter maps the bare name `Bars` to this property and keeps `Bars(sym,tf)` the method.
        protected int BarsCount => Env.Bars(Env.Symbol, (int)_Period);
        protected int BarsCalculated(int handle) => Env.BarsCalculated(handle);
        protected int CopyRates(string symbol, int period, int start, int count, ref MqlRates[] destination) =>
            Env.CopyRates(symbol, period, start, count, ref destination);
        protected int CopyRates(string symbol, int period, long startTime, long stopTime, ref MqlRates[] destination) =>
            Env.CopyRates(symbol, period, startTime, stopTime, ref destination);
        protected int CopyBuffer(int handle, int bufferNum, int start, int count, ref double[] destination) =>
            Env.CopyBuffer(handle, bufferNum, start, count, ref destination);
        protected int iMA(string symbol, int period, int maPeriod, int maShift, int method, int appliedPrice) =>
            Env.MovingAverageHandle(symbol, period, maPeriod, maShift, method, appliedPrice);
        protected int iMACD(string symbol, int period, int fastEma, int slowEma, int signalPeriod, int appliedPrice) =>
            Env.MacdHandle(symbol, period, fastEma, slowEma, signalPeriod, appliedPrice);
        protected int iRSI(string symbol, int period, int maPeriod, int appliedPrice) =>
            Env.RsiHandle(symbol, period, maPeriod, appliedPrice);
        protected int iCCI(string symbol, int period, int maPeriod, int appliedPrice) =>
            Env.CciHandle(symbol, period, maPeriod, appliedPrice);
        protected int iMFI(string symbol, int period, int maPeriod, int volumeType) =>
            Env.MfiHandle(symbol, period, maPeriod, volumeType);
        protected int iStochastic(string symbol, int period, int kPeriod, int dPeriod, int slowing, int method, int priceField) =>
            Env.StochasticHandle(symbol, period, kPeriod, dPeriod, slowing, method, priceField);
        protected int PeriodSeconds(int period = 0) => Env.PeriodSeconds(period);
        protected int GetLastError() => Env.GetLastError();

        // Direct timeseries access by shift (iOpen/iHigh/iLow/iClose/iTime/iVolume). The field codes match
        // ENUM_SERIESMODE where relevant; here Open=0, High=1, Low=2, Close=3.
        protected double iOpen(string symbol, int period, int shift) => Env.SeriesDouble(symbol, period, 0, shift);
        protected double iHigh(string symbol, int period, int shift) => Env.SeriesDouble(symbol, period, 1, shift);
        protected double iLow(string symbol, int period, int shift) => Env.SeriesDouble(symbol, period, 2, shift);
        protected double iClose(string symbol, int period, int shift) => Env.SeriesDouble(symbol, period, 3, shift);
        protected long iTime(string symbol, int period, int shift) => Env.SeriesTime(symbol, period, shift);

        // ArraySetAsSeries sets an array's indexing direction: with the flag set, element [0] is the newest value.
        // CopyBuffer/CopyRates in the host honour it (they physically arrange the copied data), so we record the flag
        // per array instance. The table keys on the array reference and holds only the series arrays.
        private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<System.Array, object> _seriesArrays = new();
        private static readonly object _seriesMark = new();
        public static bool IsSeries(System.Array array)
        {
            return array != null && _seriesArrays.TryGetValue(array, out _);
        }
        /// <summary>Carry the as-series flag to a newly allocated array (used when CopyBuffer resizes in place).</summary>
        public static void SetSeries(System.Array array, bool flag)
        {
            if (array == null) return;
            if (flag) _seriesArrays.AddOrUpdate(array, _seriesMark);
            else _seriesArrays.Remove(array);
        }
        protected static bool ArraySetAsSeries<T>(T[] array, bool flag) { SetSeries(array, flag); return true; }
        protected static int ArraySize<T>(T[] array) => array?.Length ?? 0;
        protected static bool IndicatorRelease(int handle) => true;
        protected void PrintFormat(string format, params object[] args) => Print(Sprintf(format, args));
        protected string StringFormat(string format, params object[] args) => Sprintf(format, args);

        // ---- Date and time ----------------------------------------------------------------------------------------

        protected static bool TimeToStruct(long time, ref MqlDateTime dt)
        {
            var d = System.DateTimeOffset.FromUnixTimeSeconds(time).UtcDateTime;
            dt.year = d.Year; dt.mon = d.Month; dt.day = d.Day;
            dt.hour = d.Hour; dt.min = d.Minute; dt.sec = d.Second;
            dt.day_of_week = (int)d.DayOfWeek; dt.day_of_year = d.DayOfYear - 1;
            return true;
        }

        protected static long StructToTime(ref MqlDateTime dt)
        {
            var d = new System.DateTime(dt.year, dt.mon, dt.day, dt.hour, dt.min, dt.sec, System.DateTimeKind.Utc);
            return new System.DateTimeOffset(d).ToUnixTimeSeconds();
        }

        // ---- Account and terminal --------------------------------------------------------------------------------

        protected double AccountInfoDouble(int property) => Env.AccountInfoDouble(property);
        protected long AccountInfoInteger(int property) => Env.AccountInfoInteger(property);
        protected long TerminalInfoInteger(int property) => Env.TerminalInfoInteger(property);
        protected bool OrderCalcMargin(int orderType, string symbol, double volume, double price, ref double margin)
        {
            margin = Env.OrderCalcMargin(orderType, symbol, volume, price);
            return margin >= 0.0;
        }

        // ---- Trade history ---------------------------------------------------------------------------------------

        protected bool HistorySelect(long from, long to) => Env.HistorySelect(from, to);
        protected int HistoryDealsTotal() => Env.HistoryDealsTotal();
        protected long HistoryDealGetTicket(int index) => Env.HistoryDealGetTicket(index);
        protected string HistoryDealGetString(long ticket, int property) => Env.HistoryDealGetString(ticket, property);
        protected long HistoryDealGetInteger(long ticket, int property) => Env.HistoryDealGetInteger(ticket, property);
        protected double HistoryDealGetDouble(long ticket, int property) => Env.HistoryDealGetDouble(ticket, property);

        // ---- Positions -------------------------------------------------------------------------------------------

        protected int PositionsTotal() => Env.PositionsTotal();
        protected bool PositionSelect(string symbol) => Env.PositionSelect(symbol);
        protected string PositionGetSymbol(int index) => Env.PositionGetSymbol(index);
        protected long PositionGetInteger(int property) => Env.PositionGetInteger(property);
        protected double PositionGetDouble(int property) => Env.PositionGetDouble(property);
        protected string PositionGetString(int property) => Env.PositionGetString(property);
        protected long PositionGetTicket(int index) => Env.PositionGetTicket(index);

        // Truthiness (B) and bool-as-number (I) live in MqlConv so both the generated class and its static globals
        // holder G can see them via `using static`; see MqlConv.cs.

        // ---- Numeric and output built-ins ------------------------------------------------------------------------

        protected static double NormalizeDouble(double value, int digits) =>
            Math.Round(value, Math.Max(0, Math.Min(15, digits)), MidpointRounding.AwayFromZero);

        /// <summary>MQL printf: a C-style formatted print. A starter sprintf (%d/%i/%u/%f/%g/%s/%c/%%).</summary>
        protected void printf(string format, params object[] arguments) => Env.Print(Sprintf(format, arguments));

        // Math built-ins that are plain .NET equivalents.
        protected static double MathAbs(double value) => Math.Abs(value);
        protected static double MathMax(double a, double b) => Math.Max(a, b);
        protected static double MathMin(double a, double b) => Math.Min(a, b);
        protected static double MathSqrt(double value) => Math.Sqrt(value);
        protected static double MathPow(double b, double e) => Math.Pow(b, e);
        protected static double MathRound(double value) => Math.Round(value, MidpointRounding.AwayFromZero);
        protected static double MathFloor(double value) => Math.Floor(value);
        protected static double MathCeil(double value) => Math.Ceiling(value);
        protected static int MathRand() => _rand.Next(0, 32768);   // MQL MathRand: 0..32767
        protected static double MathMod(double a, double b) => a % b;
        protected static double MathLog(double value) => Math.Log(value);
        protected static double MathLog10(double value) => Math.Log10(value);
        protected static double MathExp(double value) => Math.Exp(value);
        protected static double MathSin(double value) => Math.Sin(value);
        protected static double MathCos(double value) => Math.Cos(value);
        protected static double MathTan(double value) => Math.Tan(value);
        protected static double MathArcsin(double value) => Math.Asin(value);
        protected static double MathArccos(double value) => Math.Acos(value);
        protected static double MathArctan(double value) => Math.Atan(value);
        // MQL MathIsValidNumber: true unless the value is NaN or infinity.
        protected static bool MathIsValidNumber(double value) => !double.IsNaN(value) && !double.IsInfinity(value);

        [ThreadStatic] private static Random _randField;
        private static Random _rand => _randField ??= new Random(1);

        // ---- Output formatting -----------------------------------------------------------------------------------

        /// <summary>MQL concatenates Print/Comment arguments with no separator. Numbers use the invariant culture;
        /// a double keeps MetaTrader's default of up to 8 fractional digits with trailing zeros trimmed (refined
        /// against the MT5 tester when the differential test runs).</summary>
        protected static string Concat(object[] arguments)
        {
            if (arguments == null || arguments.Length == 0) return string.Empty;
            var sb = new StringBuilder();
            foreach (var a in arguments) sb.Append(Format(a));
            return sb.ToString();
        }

        private static string Format(object value)
        {
            switch (value)
            {
                case null: return string.Empty;
                case double d: return FormatDouble(d);
                case float f: return FormatDouble(f);
                case bool b: return b ? "true" : "false";
                case IFormattable fmt: return fmt.ToString(null, CultureInfo.InvariantCulture);
                default: return value.ToString();
            }
        }

        private static string FormatDouble(double d)
        {
            if (double.IsNaN(d)) return "nan";
            if (double.IsPositiveInfinity(d)) return "inf";
            if (double.IsNegativeInfinity(d)) return "-inf";
            // MetaTrader prints a double with 8 fractional digits, then trims trailing zeros (keeping one).
            string s = d.ToString("F8", CultureInfo.InvariantCulture);
            if (s.Contains('.'))
            {
                s = s.TrimEnd('0');
                if (s.EndsWith(".")) s += "0";
            }
            return s;
        }

        // A starter C-style sprintf: the conversions (d/i/u/f/g/e/s/c/x/X/%) with an optional precision for the
        // floating forms. Field width and flags are not applied yet (a later refinement for printf fidelity).
        protected static string Sprintf(string format, object[] args)
        {
            if (string.IsNullOrEmpty(format)) return string.Empty;
            if (args == null) args = Array.Empty<object>();
            var sb = new StringBuilder();
            int ai = 0;
            for (int i = 0; i < format.Length; i++)
            {
                char c = format[i];
                if (c != '%') { sb.Append(c); continue; }
                i++;
                if (i >= format.Length) { sb.Append('%'); break; }
                if (format[i] == '%') { sb.Append('%'); continue; }
                while (i < format.Length && "-+ 0#".IndexOf(format[i]) >= 0) i++;    // flags (not applied yet)
                while (i < format.Length && char.IsDigit(format[i])) i++;            // width (not applied yet)
                int precision = -1;
                if (i < format.Length && format[i] == '.')
                {
                    i++;
                    int p = 0; bool any = false;
                    while (i < format.Length && char.IsDigit(format[i])) { p = p * 10 + (format[i] - '0'); i++; any = true; }
                    precision = any ? p : 0;
                }
                while (i < format.Length && "lhLqjzt".IndexOf(format[i]) >= 0) i++;  // length modifiers
                if (i >= format.Length) break;
                char conv = format[i];
                object arg = ai < args.Length ? args[ai++] : null;
                sb.Append(FormatConversion(conv, precision, arg));
            }
            return sb.ToString();
        }

        private static string FormatConversion(char conv, int precision, object arg)
        {
            switch (conv)
            {
                case 'd':
                case 'i':
                case 'u':
                    return Convert.ToInt64(arg ?? 0L, CultureInfo.InvariantCulture).ToString(CultureInfo.InvariantCulture);
                case 'x':
                    return Convert.ToInt64(arg ?? 0L, CultureInfo.InvariantCulture).ToString("x", CultureInfo.InvariantCulture);
                case 'X':
                    return Convert.ToInt64(arg ?? 0L, CultureInfo.InvariantCulture).ToString("X", CultureInfo.InvariantCulture);
                case 'f':
                case 'F':
                    return Convert.ToDouble(arg ?? 0.0, CultureInfo.InvariantCulture)
                        .ToString("F" + (precision < 0 ? 6 : precision), CultureInfo.InvariantCulture);
                case 'e':
                case 'E':
                    return Convert.ToDouble(arg ?? 0.0, CultureInfo.InvariantCulture)
                        .ToString((conv == 'e' ? "e" : "E") + (precision < 0 ? 6 : precision), CultureInfo.InvariantCulture);
                case 'g':
                case 'G':
                    return FormatDouble(Convert.ToDouble(arg ?? 0.0, CultureInfo.InvariantCulture));
                case 'c':
                    return arg == null ? string.Empty : Convert.ToChar(arg, CultureInfo.InvariantCulture).ToString();
                case 's':
                    return arg?.ToString() ?? string.Empty;
                default:
                    return "%" + conv;
            }
        }
    }
}
