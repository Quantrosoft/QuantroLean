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
    public abstract class MqlProgram
    {
        private IMqlEnvironment _env;

        /// <summary>The host attaches the world before the first event.</summary>
        public void Attach(IMqlEnvironment environment) => _env = environment;

        // ---- Event dispatch: the emitter overrides the hooks for the handlers the EA defines ---------------------

        /// <summary>Runs OnInit and returns its retcode (INIT_SUCCEEDED when the handler is <c>void</c> or absent).</summary>
        public virtual int DispatchInit() => MqlConstants.INIT_SUCCEEDED;
        public virtual void DispatchTick() { }
        public virtual void DispatchDeinit(int reason) { }
        public virtual void DispatchTimer() { }

        // ---- Predefined variables --------------------------------------------------------------------------------

        protected string _Symbol => _env.Symbol;
        protected ENUM_TIMEFRAMES _Period => _env.Period;

        // ---- Built-in functions (starter subset; grows with the corpus) ------------------------------------------

        protected void Print(params object[] arguments) => _env.Print(Concat(arguments));
        protected void Comment(params object[] arguments) => _env.Comment(Concat(arguments));

        protected long TimeCurrent() => _env.TimeCurrent();

        protected double SymbolInfoDouble(string symbol, ENUM_SYMBOL_INFO_DOUBLE property) =>
            _env.SymbolInfoDouble(symbol, property);
        protected long SymbolInfoInteger(string symbol, ENUM_SYMBOL_INFO_INTEGER property) =>
            _env.SymbolInfoInteger(symbol, property);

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
    }
}
