/*
MIT License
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
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Numerics;
using System.Text;
using System.Text.RegularExpressions;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>Operators the generated code cannot write as plain C#.</summary>
    public static class Op
    {
        /// <summary>
        /// `/`. Two const ints divide with truncation toward zero up to Pine v5, a float result otherwise. Evidence
        /// for v4: OpenPineScript tests/v4/runtime/int_division_tv.test.ts records a TradingView probe (1 / 3 = 0,
        /// -7 / 2 = -3, bar_index / 7 fractional). A division by zero keeps the IEEE result (x / 0 is +-infinity,
        /// 0 / 0 is NaN) and na() is true for both: the same file's sibling
        /// tests/common/references_and_security_tv.test.ts records the probe "na-inf" (na(close / 0.0) true,
        /// nz(x, -1) = -1, x > 0 true at v5 and v6).
        /// </summary>
        public static double IntDiv(double a, double b)
        {
            double q = a / b;
            return double.IsFinite(q) ? Math.Truncate(q) : q;
        }

        /// <summary>`%`: the remainder with the sign of the dividend (C's fmod), na for na operands.</summary>
        public static double Mod(double a, double b) => a % b;

        /// <summary>A number used as a condition (Pine v5 and earlier) or cast by bool(): true when not na and further than
        /// 1e-10 from zero (measured on TradingView by PyneSys: PyneCore t11_na_semantics test_077 and t30_lowering
        /// test_102, the boundary is false).</summary>
        public static bool Bool(double x) => Math.Abs(x) > G.Epsilon;

        /// <summary>`+` of display.* or text.format_* values: both sets together, a member at most once (measured on
        /// TradingView by PyneSys, PyneCore t11_viz tests 015 and 016: the bit masks of a chart's metadata and drawings).</summary>
        public static double Union(double a, double b) => (int)a | (int)b;

        /// <summary>`-` of display.* or text.format_* values: the first set without the members of the second, which need not
        /// be in it (the same measurements).</summary>
        public static double Without(double a, double b) => (int)a & ~(int)b;

        /// <summary>1 for any constant but zero, however small: bool(1e-10) is true (PyneCore t30_lowering test_134,
        /// measured in v5 and v6).</summary>
        public static double NotZero(double x) => double.IsNaN(x) ? x : x != 0 ? 1 : 0;
        public static bool Bool(bool x) => x;
        public static bool Bool(object? x) => x switch
        {
            null => false,
            bool b => b,
            double d => Bool(d),
            _ => true,
        };

        public static double Num(bool b) => b ? 1 : 0;
        public static double Num(PineBool b) => b.IsNa ? double.NaN : b ? 1 : 0;

        public static string Concat(string? a, string? b)
        {
            a ??= "";
            b ??= "";
            PineLimits.Characters((double)a.Length + b.Length, "A text put together with '+'");
            return a + b;
        }

        /// <summary>Equality of two values of a reference type (user objects compare by reference).</summary>
        public static bool Same(object? a, object? b) => a is null || b is null ? a is null && b is null : a.Equals(b);
    }

    /// <summary>Built-in constants that are not strings: colors, numbers and the display flags.</summary>
    public static class K
    {
        public static readonly PineColor color_black = PineColor.FromHex("#363A45");
        public static readonly PineColor color_silver = PineColor.FromHex("#B2B5BE");
        public static readonly PineColor color_gray = PineColor.FromHex("#787B86");
        public static readonly PineColor color_white = PineColor.FromHex("#FFFFFF");
        public static readonly PineColor color_maroon = PineColor.FromHex("#880E4F");
        public static readonly PineColor color_red = PineColor.FromHex("#FF5252");
        public static readonly PineColor color_purple = PineColor.FromHex("#9C27B0");
        public static readonly PineColor color_fuchsia = PineColor.FromHex("#E040FB");
        public static readonly PineColor color_green = PineColor.FromHex("#4CAF50");
        public static readonly PineColor color_lime = PineColor.FromHex("#00E676");
        public static readonly PineColor color_olive = PineColor.FromHex("#808000");
        public static readonly PineColor color_yellow = PineColor.FromHex("#FFEB3B");
        public static readonly PineColor color_navy = PineColor.FromHex("#311B92");
        public static readonly PineColor color_blue = PineColor.FromHex("#2962ff");
        public static readonly PineColor color_teal = PineColor.FromHex("#00897B");
        public static readonly PineColor color_orange = PineColor.FromHex("#FF9800");
        public static readonly PineColor color_aqua = PineColor.FromHex("#00BCD4");

        // v6 changed three of them (migration guide to v6, "Color changes"; measured for color.red).
        public static readonly PineColor color_red_v6 = PineColor.FromHex("#F23645");
        public static readonly PineColor color_teal_v6 = PineColor.FromHex("#089981");
        public static readonly PineColor color_yellow_v6 = PineColor.FromHex("#FDD835");

        public const double math_pi = 3.1415926535897932;
        public const double math_phi = 1.6180339887498948;
        public const double math_rphi = 0.6180339887498948;
        public const double math_e = 2.7182818284590452;

        public const double dayofweek_sunday = 1;
        public const double dayofweek_monday = 2;
        public const double dayofweek_tuesday = 3;
        public const double dayofweek_wednesday = 4;
        public const double dayofweek_thursday = 5;
        public const double dayofweek_friday = 6;
        public const double dayofweek_saturday = 7;

        // reference v6 (read 09.12.2026): "The value is 1 (aggressor.buy) if the aggressor is a buyer, 2 (aggressor.sell)
        // if the aggressor is a seller".
        public const double aggressor_buy = 1;
        public const double aggressor_sell = 2;

        public const double dividends_future_amount = double.NaN;
        public const double dividends_future_ex_date = double.NaN;
        public const double dividends_future_pay_date = double.NaN;

        // Display flags combine with + and -.
        public const double display_none = 0;
        public const double display_pane = 1;
        public const double display_data_window = 2;
        public const double display_price_scale = 4;
        public const double display_status_line = 8;
        public const double display_pine_screener = 16;
        public const double display_all = 31;
        public const double text_format_none = 0;
        public const double text_format_bold = 1;
        public const double text_format_italic = 2;
    }

    /// <summary>The built-in functions: `ta.sma` is <c>P.ta_sma</c>. A function that reads the bars takes the context
    /// first, a stateful one (ta.*, request.*, math.sum, fixnan) then its call site's state.</summary>
    public static partial class P
    {
        // --- values to text ---------------------------------------------------------------------------------------

        /// <summary>A value as str.tostring() writes it without a format (numbers by <see cref="NumberText"/>).</summary>
        public static string FormatValue(object? x) => x switch
        {
            null => "NaN",
            double d => NumberText.ToStringDefault(d),
            bool b => b ? "true" : "false",
            string s => s,
            PineColor c => c.ToString(),
            _ => x.ToString() ?? "",
        };

        /// <summary>An element of an array as a text: an na string is "" (see na(string)).</summary>
        internal static string FormatElement<T>(T x) => x is null && typeof(T) == typeof(string) ? "" : FormatValue(x);

        /// <summary>A number as str.tostring() writes it with a format (see <see cref="NumberText.ToString"/>); the na
        /// string as the format is no format.</summary>
        public static string FormatNumber(double x, string? format, double mintick = double.NaN) =>
            NumberText.ToString(x, string.IsNullOrEmpty(format) ? null : format, mintick);

        // --- na, nz, fixnan, casts ---------------------------------------------------------------------------------

        /// <summary>na(): true for na and for an infinite number (see <see cref="Op.IntDiv"/>).</summary>
        public static bool na(double x) => !double.IsFinite(x);
        public static bool na(bool x) => false;
        public static bool na(PineBool x) => x.IsNa;
        /// <summary>A string is na when it is empty: TradingView does not tell the na string from "" (PyneCore
        /// types/na.py and lib/string.py: "it prints empty, concatenates as nothing and na("") is true"; measured there:
        /// str.contains("abc", na) is true, str.format(na pattern) is ""). The runtime keeps null for the na string and
        /// reads it as "" everywhere.</summary>
        public static bool na(string? x) => string.IsNullOrEmpty(x);
        public static bool na(PineColor x) => x.IsNa;
        public static bool na(PineTable? x) => x is null || x.Replaced;
        public static bool na(object? x) =>
            x is null || x is double d && !double.IsFinite(d) || x is PineColor c && c.IsNa || x is string { Length: 0 } || x is PineTable { Replaced: true }
            || x is PineBool { IsNa: true };

        public static double nz(double source) => double.IsFinite(source) ? source : 0;
        public static double nz(double source, double replacement) => double.IsFinite(source) ? source : replacement;
        public static bool nz(bool source) => source;
        public static bool nz(bool source, bool replacement) => source;
        public static PineBool nz(PineBool source) => source.Known;
        public static PineBool nz(PineBool source, PineBool replacement) => source.IsNa ? replacement : source;
        // An na color becomes the transparent black 0, 0, 0 with the transparency 100, which is not na (measured, v6).
        public static PineColor nz(PineColor source) => source.IsNa ? PineColor.FromBytes(0, 0, 0, 0) : source;
        public static PineColor nz(PineColor source, PineColor replacement) => source.IsNa ? replacement : source;

        private sealed class FixState<T>
        {
            public T Last = Na<T>.Value;
            public int Bar = -1;
            public T Committed = Na<T>.Value;
        }

        /// <summary>fixnan(): na replaced by the last value that was not na.</summary>
        public static double fixnan(PineContext C, CallState cs, double source)
        {
            var s = cs.Get<FixState<double>>();
            if (s.Bar != C.Bar)
            {
                s.Committed = s.Last;
                s.Bar = C.Bar;
            }
            s.Last = double.IsFinite(source) ? source : s.Committed;
            return s.Last;
        }

        public static PineColor fixnan(PineContext C, CallState cs, PineColor source)
        {
            var s = cs.Get<FixState<PineColor>>();
            if (s.Bar != C.Bar)
            {
                s.Committed = s.Last;
                s.Bar = C.Bar;
            }
            s.Last = source.IsNa ? s.Committed : source;
            return s.Last;
        }

        public static bool fixnan(PineContext C, CallState cs, bool source) => source;

        private sealed class FixBool { public PineBool Last, Committed; public int Bar = int.MinValue; }

        public static PineBool fixnan(PineContext C, CallState cs, PineBool source)
        {
            var s = cs.Get<FixBool>();
            if (s.Bar != C.Bar)
            {
                s.Committed = s.Last;
                s.Bar = C.Bar;
            }
            s.Last = source.IsNa ? s.Committed : source;
            return s.Last;
        }

        /// <summary>int(): na stays na, a float is truncated toward zero (reference: "Casts na or truncates float
        /// value to int").</summary>
        public static double @int(double x) => double.IsFinite(x) ? Math.Truncate(x) : double.NaN;
        public static double @float(double x) => x;
        public static bool @bool(double x) => Op.Bool(x);
        public static bool @bool(bool x) => x;
        public static PineBool @bool(PineBool x) => x;
        /// <summary>bool() of a number where a bool can be na (see <see cref="PineBool"/>).</summary>
        public static PineBool bool_na(double x) => PineBool.From(x);
        public static bool @bool(PineColor x) => !x.IsNa;
        public static string? @string(string? x) => x;
        public static PineColor color(PineColor x) => x;
        public static PineLine? line(PineLine? x) => x;
        public static PineLabel? label(PineLabel? x) => x;
        public static PineBox? box(PineBox? x) => x;
        public static PineTable? table(PineTable? x) => x;
        public static PineLinefill? linefill(PineLinefill? x) => x;

        // --- math -----------------------------------------------------------------------------------------------

        public static double math_abs(double number) => Math.Abs(number);
        public static double math_acos(double angle) => Math.Acos(angle);
        public static double math_asin(double angle) => Math.Asin(angle);
        public static double math_atan(double angle) => Math.Atan(angle);
        public static double math_cos(double angle) => Math.Cos(angle);
        public static double math_sin(double angle) => Math.Sin(angle);
        public static double math_tan(double angle) => Math.Tan(angle);
        public static double math_exp(double number) => Math.Exp(number);
        public static double math_log(double number) => Math.Log(number);
        public static double math_log10(double number) => Math.Log10(number);
        public static double math_sqrt(double number) => Math.Sqrt(number);
        public static double math_pow(double @base, double exponent) => Math.Pow(@base, exponent);
        public static double math_ceil(double number) => Math.Ceiling(number);
        public static double math_floor(double number) => Math.Floor(number);
        public static double math_sign(double number) => double.IsNaN(number) ? double.NaN : Math.Sign(number);
        public static double math_todegrees(double radians) => radians * 180 / Math.PI;
        public static double math_toradians(double degrees) => degrees * Math.PI / 180;

        /// <summary>math.round(): to an integer, ties away from zero, the fraction compared exactly (measured on
        /// TradingView by PyneSys, PyneCore lib/math.py: 452523.49999999994 is 452523, 2.5 is 3, -2.5 is -3).</summary>
        public static double math_round(double number) =>
            double.IsFinite(number) ? Math.Round(number, MidpointRounding.AwayFromZero) : double.NaN;

        /// <summary>The tolerance of a tie when rounding to decimals or ticks (<see cref="G.Epsilon"/>).</summary>
        private const double RoundTieTolerance = 1e-10;

        /// <summary>Whether a non-negative value rounds up from <paramref name="units"/> (its floor): above the tie,
        /// or at most 1e-10 below it, measured on the exact value <paramref name="scaled"/> + <paramref name="error"/>
        /// (the double product and its rounding error). Away from the tie the double decides.</summary>
        private static bool RoundsUp(double scaled, double error, double units)
        {
            double offset = scaled - units - 0.5;
            double slack = 1e-9 + scaled * 1.8e-15;
            if (offset > -slack && offset < slack)
                return offset + error >= -RoundTieTolerance;
            return offset > 0;
        }

        /// <summary>math.round(number, precision) as PyneSys measured it on TradingView (PyneCore lib/math.py, probes
        /// mr1-mr14, mrp1, mrp2): a precision of 0 or below rounds to an integer (1234.5678 at -2 is 1235); a positive
        /// one keeps the integer part and rounds only the fraction, i + round(f * s) / s with s = 1 / 10^-precision,
        /// the tie decided on the exact product with the 1e-10 tolerance (13.887175 at 5 rounds up, 63.986275 at 5
        /// down); above 16 the precision is 16; a negative result rounded to nothing is 0. A fractional precision is
        /// refused: TradingView takes 10^-precision from its runtime's pow, which this runtime's pow matches at every
        /// integral precision but not at every fractional one. An na precision is refused (not measured).</summary>
        public static double math_round(double number, double precision)
        {
            if (double.IsNaN(precision))
                throw new PineNotSupportedException("math.round() with an na precision (not measured on TradingView)");
            if (precision > 0 && precision < 16 && precision != Math.Floor(precision))
                throw new PineNotSupportedException("math.round() with a fractional precision (TradingView's runtime pow is not reproduced)");
            if (!double.IsFinite(number))
                return double.NaN;
            bool negative = number < 0;
            double magnitude = negative ? -number : number;
            if (precision <= 0)
                return math_round(number);
            double value = RoundFraction(magnitude, 1.0 / Math.Pow(10.0, -Math.Min(precision, 16)));
            return negative ? 0.0 - value : value;
        }

        /// <summary>math.round() of constants, which TradingView's compiler computes, as PyneSys measured it (PyneCore
        /// t30_lowering test_134, probes roundconst to roundconst9): the number is rounded to 15 decimals first, ties away
        /// from zero, and then to an integer (3.4999999999999996 is 4, a series gives 3); with a precision above 0 the number of
        /// 15 decimals times 10^precision is rounded to that many decimals and then to an integer (1.245 at 1 is 1.3, a
        /// series gives 1.2); from 15 up it is the number of 15 decimals (measured at 17 and 100). A fractional precision is
        /// refused as for a series: the compiler's own pow is not reproduced at 3.5.</summary>
        public static double math_round_const(double number, double precision = 0)
        {
            if (double.IsNaN(precision))
                throw new PineNotSupportedException("math.round() with an na precision (not measured on TradingView)");
            if (precision > 0 && precision < 15 && precision != Math.Floor(precision))
                throw new PineNotSupportedException("math.round() with a fractional precision (TradingView's compiler pow is not reproduced)");
            if (!double.IsFinite(number))
                return double.NaN;
            double value = Decimals(number, 15);
            if (precision <= 0)
                return math_round(value);
            if (precision >= 15)
                return value;
            double scale = Math.Pow(10.0, precision);
            return math_round(Decimals(value * scale, (int)precision)) / scale;
        }

        /// <summary>The double next to the number's exact value rounded to so many decimals, ties away from zero.</summary>
        private static double Decimals(double number, int decimals)
        {
            long bits = BitConverter.DoubleToInt64Bits(Math.Abs(number));
            int exponent = (int)(bits >> 52);
            var mantissa = new BigInteger(exponent == 0 ? bits : bits & 0xFFFFFFFFFFFFFL | 0x10000000000000L);
            int shift = 1075 - Math.Max(exponent, 1);
            if (shift <= 0)
                return number;
            // mantissa / 2^shift * 10^decimals + 1/2, cut to an integer
            var units = (mantissa * BigInteger.Pow(10, decimals) + (BigInteger.One << (shift - 1))) >> shift;
            double value = double.Parse(units.ToString(CultureInfo.InvariantCulture) + "E-" + decimals.ToString(CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
            return number < 0 ? 0.0 - value : value;
        }

        private static double RoundFraction(double magnitude, double scale)
        {
            double fraction = magnitude % 1.0;
            double scaled = fraction * scale;
            double units = Math.Floor(scaled);
            if (RoundsUp(scaled, Math.FusedMultiplyAdd(fraction, scale, -scaled), units))
                units += 1;
            return magnitude - fraction + units / scale;
        }

        /// <summary>math.round_to_mintick as PyneSys measured it on TradingView (PyneCore lib/math.py). A mintick below 1
        /// rounds as math.round() with a precision does: the integer part stays and the fraction goes to the grid of
        /// 1 / mintick (16.12.2026, EURUSD 30m, NIFTY 30m, BTCUSDT 30m: 1.1532213 is 1.1532200000000001 at 0.00001, not
        /// the double nearest to 1.15322). From 1 up the position on the tick grid is number * pricescale / minmove (the
        /// integer pair, not the double mintick), rounded half away from zero with the tie decided on the exact product
        /// with the 1e-10 tolerance, and the result is units * minmove / pricescale.</summary>
        public static double math_round_to_mintick(PineContext C, double number)
        {
            if (!double.IsFinite(number))
                return double.NaN;
            double pricescale = C.syminfo_pricescale, minmove = C.syminfo_minmove;
            bool negative = number < 0;
            double magnitude = negative ? -number : number;
            if (minmove < pricescale)
            {
                double value = RoundFraction(magnitude, 1.0 / (minmove / pricescale));
                return negative ? 0.0 - value : value;
            }
            double product = magnitude * pricescale;
            double error = Math.FusedMultiplyAdd(magnitude, pricescale, -product);
            double scaled = product / minmove;
            double units = Math.Floor(scaled);
            // The exact position is (product + error) / minmove; near the tie (product - (units + 0.5) * minmove) is
            // exact, so the offset in grid units is that plus the error, over minmove.
            double offset = scaled - units - 0.5;
            double slack = 1e-6 + scaled * 1.8e-15;
            bool up = offset > -slack && offset < slack
                ? (product - (units + 0.5) * minmove + error) / minmove >= -RoundTieTolerance
                : offset > 0;
            if (up)
                units += 1;
            return (negative ? -units : units) * minmove / pricescale;
        }

        /// <summary>math.max/min: na if any argument is na. Evidence: OpenPineScript's TradingView golden log
        /// conformance/v5/golden/harness_loops (BINANCE:BTCUSDT 1D): `maxHigh := math.max(maxHigh, high[i])` over 20 bars
        /// logs NaN on the first bar, where high[i] beyond the history is na.</summary>
        public static double math_max(double number0, params double[] number1)
        {
            double m = number0;
            foreach (var x in number1)
            {
                if (double.IsNaN(x) || double.IsNaN(m))
                    return double.NaN;
                if (x > m)
                    m = x;
            }
            return m;
        }

        public static double math_min(double number0, params double[] number1)
        {
            double m = number0;
            foreach (var x in number1)
            {
                if (double.IsNaN(x) || double.IsNaN(m))
                    return double.NaN;
                if (x < m)
                    m = x;
            }
            return m;
        }

        /// <summary>math.avg(): two numbers are added as they are, from three on every addition carries the rest of the one before
        /// it, and the last rest goes into the sum before the division (measured by PyneSys on TradingView, PyneCore
        /// lib/math.py avg(), probes m569 to m576).</summary>
        public static double math_avg(params double[] number) =>
            number.Length == 0 ? double.NaN : number.Length == 1 ? number[0] : math_avg(number[0], number.AsSpan(1));

        // Without an array per call (math.avg runs in loops); the sum starts at 0 (0 + -0 is 0).
        public static double math_avg(double number0, double number1)
        {
            double s = 0;
            s += number0;
            s += number1;
            return s / 2;
        }

        public static double math_avg(double number0, params double[] number1) => math_avg(number0, number1.AsSpan());

        private static double math_avg(double number0, ReadOnlySpan<double> others)
        {
            if (others.Length < 2)
                return others.Length == 0 ? number0 : math_avg(number0, others[0]);
            double sum = 0 + number0, rest = 0;
            foreach (double x in others)
            {
                double term = x + rest, next = sum + term;
                rest = term - (next - sum);
                sum = next;
            }
            return (sum + rest) / (others.Length + 1);
        }

        /// <summary>math.random(): a pseudo-random number in [min, max). With a seed TradingView draws the numbers of
        /// java.util.Random(seed).nextDouble(), and every call has its own sequence: two calls with the same seed give
        /// the same numbers (measured, Tealstreet/tealscript-oracle: 0 of 24779 bars differ). Without a seed the run uses
        /// a fixed one so that a backtest is repeatable.</summary>
        public static double math_random(PineContext C, CallState cs, double min = 0, double max = 1, double seed = double.NaN)
        {
            C.RefuseInOrderFillPass("math.random()");
            double next = double.IsNaN(seed) ? C.Unseeded.NextDouble() : cs.Get<JavaRandoms>().Next((long)seed);
            return min + next * (max - min);
        }

        /// <summary>The generators of one math.random() call, one per seed: the 48-bit linear congruential generator the
        /// documentation of java.util.Random prescribes, nextDouble() from 26 and 27 of its bits.</summary>
        private sealed class JavaRandoms
        {
            private const long Multiplier = 0x5DEECE66D, Mask = (1L << 48) - 1;
            private readonly Dictionary<long, long> _states = new Dictionary<long, long>();

            public double Next(long seed)
            {
                if (!_states.TryGetValue(seed, out long s))
                    s = (seed ^ Multiplier) & Mask;
                s = (s * Multiplier + 0xB) & Mask;
                long high = s >> 22;
                s = (s * Multiplier + 0xB) & Mask;
                _states[seed] = s;
                return ((high << 27) + (s >> 21)) * (1.0 / (1L << 53));
            }
        }

        // --- strings -----------------------------------------------------------------------------------------------

        public static string str_tostring(PineContext C, double value, string? format = null) => FormatNumber(value, format, C.syminfo_mintick);
        public static string str_tostring(PineContext C, bool value, string? format = null) => value ? "true" : "false";
        public static string str_tostring(PineContext C, PineBool value, string? format = null) => value.ToString();
        public static string str_tostring(PineContext C, string? value, string? format = null) => value ?? "";
        public static string str_tostring(PineContext C, PineColor value, string? format = null) => value.ToString();
        // An array prints its elements with the same format, a matrix one such line per row and nothing when it is
        // empty (PyneCore t05_string test_018, measured: matrix.new<float>(2, 2, 1.5) is "[1.5, 1.5]\n[1.5, 1.5]").
        public static string str_tostring<T>(PineContext C, PineArray<T>? value, string? format = null) =>
            value is null ? "NaN" : "[" + string.Join(", ", value.Items.Select(x => Element(C, x, format))) + "]";
        public static string str_tostring<T>(PineContext C, PineMatrix<T>? value, string? format = null) =>
            value is null ? "NaN" : string.Join("\n", value.Rows.Select(r => "[" + string.Join(", ", r.Select(x => Element(C, x, format))) + "]"));

        // An element of an array or matrix: an na string element prints as the na string "" (see na(string)).
        private static string Element<T>(PineContext C, T x, string? format) =>
            x is double d ? FormatNumber(d, format, C.syminfo_mintick) : FormatElement(x);
        public static string str_tostring(PineContext C, object? value, string? format = null) => value is double d ? FormatNumber(d, format, C.syminfo_mintick) : FormatValue(value);

        // The str.* functions read the na string as "" (see na(string)), as PyneCore lib/string.py does with its
        // measured cases: str.contains("abc", na) is true.
        public static double str_length(string? @string) => (@string ?? "").Length;
        public static string str_lower(string? source) => (source ?? "").ToLowerInvariant();
        public static string str_upper(string? source) => (source ?? "").ToUpperInvariant();
        public static string str_trim(string? source) => (source ?? "").Trim();
        public static bool str_contains(string? source, string? str) => (source ?? "").Contains(str ?? "", StringComparison.Ordinal);
        public static bool str_startswith(string? source, string? str) => (source ?? "").StartsWith(str ?? "", StringComparison.Ordinal);
        public static bool str_endswith(string? source, string? str) => (source ?? "").EndsWith(str ?? "", StringComparison.Ordinal);
        public static double str_pos(string? source, string? str)
        {
            int i = (source ?? "").IndexOf(str ?? "", StringComparison.Ordinal);
            return i < 0 ? double.NaN : i;
        }

        /// <summary>str.substring(): positions truncated; an na begin_pos is 0 and an na end_pos the end of the source
        /// (PyneCore lib/string.py, measured on TradingView: substring("hello", na) is "hello", substring("hello", 3,
        /// na) is "lo"); a negative begin_pos or an end_pos before it stops the script (PyneCore's
        /// ArgumentNegativeError and ArgumentOrderError; TradingView's wording is not known).</summary>
        public static string str_substring(string? source, double begin_pos, double end_pos = double.NaN)
        {
            source ??= "";
            double b0 = double.IsNaN(begin_pos) ? 0 : Math.Truncate(begin_pos);
            if (b0 < 0)
                throw new PineRuntimeException($"In 'str.substring()' function. The 'begin_pos' argument ({b0}) is negative.");
            double e0 = double.IsNaN(end_pos) ? source.Length : Math.Truncate(end_pos);
            if (e0 < b0)
                throw new PineRuntimeException($"In 'str.substring()' function. The 'end_pos' argument ({e0}) is less than 'begin_pos' ({b0}).");
            int b = (int)Math.Min(b0, source.Length), e = (int)Math.Min(e0, source.Length);
            return source.Substring(b, e - b);
        }

        /// <summary>str.replace_all(): an empty target is an insertion point before every character and at the end, as
        /// in Java, JavaScript and Python ("abc" with "" by "-" gives "-a-b-c-"; PyneCore lib/string.py).</summary>
        public static string str_replace_all(string? source, string? target, string? replacement)
        {
            source ??= "";
            replacement ??= "";
            if (string.IsNullOrEmpty(target))
            {
                PineLimits.Characters(source.Length + (source.Length + 1.0) * replacement.Length, "The result of str.replace_all()");
                var sb = new StringBuilder(replacement);
                foreach (char ch in source)
                    sb.Append(ch).Append(replacement);
                return sb.ToString();
            }
            if (replacement.Length > target.Length)
            {
                double count = 0;
                for (int i = source.IndexOf(target, StringComparison.Ordinal); i >= 0; i = source.IndexOf(target, i + target.Length, StringComparison.Ordinal))
                    count++;
                PineLimits.Characters(source.Length + count * (replacement.Length - target.Length), "The result of str.replace_all()");
            }
            return source.Replace(target, replacement, StringComparison.Ordinal);
        }

        /// <summary>str.replace(): the occurrence-th match of an overlapping left-to-right scan; an na occurrence is the
        /// first; an empty target is the insertion point at character position occurrence, clamped to the end (PyneCore
        /// lib/string.py, measured on TradingView: replace("aaa", "a", "-", na) is "-aa", replace("abc", "", "-", 2) is
        /// "ab-c", replace("abc", "", "-", 4) is "abc-", replace("aaa", "aa", "-", 1) is "a-").</summary>
        public static string str_replace(string? source, string? target, string? replacement, double occurrence = 0)
        {
            source ??= "";
            target ??= "";
            replacement ??= "";
            double n = double.IsNaN(occurrence) ? 0 : Math.Truncate(occurrence);
            if (n < 0)
                return source;
            int index;
            if (target.Length == 0)
                index = (int)Math.Min(n, source.Length);
            else
            {
                index = -1;
                for (double k = 0; k <= n; k++)
                {
                    index = source.IndexOf(target, index + 1, StringComparison.Ordinal);
                    if (index < 0)
                        return source;
                }
            }
            return PineLimits.Text(source.Substring(0, index) + replacement + source.Substring(index + target.Length), "The result of str.replace()");
        }

        /// <summary>str.repeat(): an na source or count, and a count of zero or less, give the na string ""; an na
        /// separator is "" (PyneCore lib/string.py).</summary>
        public static string str_repeat(string? source, double repeat, string? separator = "")
        {
            // Measured on TradingView, Tealstreet/tealscript-oracle, v6 ("V3-BOUNDS-06").
            if (repeat <= -1)
                throw new PineRuntimeException($"Invalid value of the 'repeat' parameter '{((int)repeat).ToString(CultureInfo.InvariantCulture)}' in the 'str.repeat' function. It must be >= 0.");
            if (source is null || double.IsNaN(repeat) || repeat < 1)
                return "";
            PineLimits.Characters(source.Length * Math.Truncate(repeat) + (separator ?? "").Length * (Math.Truncate(repeat) - 1), "The result of str.repeat()");
            return string.Join(separator ?? "", Enumerable.Repeat(source, (int)repeat));
        }

        /// <summary>str.split. An empty part between two separators stays (measured on TradingView in v5 and v6,
        /// Tealstreet/tealscript-oracle, "string operations": split("a,,b", ",") has three parts, the second of length 0).
        /// Whether one at either end stays is not settled, so a split that gives one is refused. PyneCore's tests
        /// (tests/t01_lib/t05_string/test_001_str.py:125-133) keep them and give [""] for split("", ","), noted as
        /// matching TradingView; a published script whose input defaults all end with the separator and that reads
        /// field 1 of every part behind a size check (bb9bb5712ba7) could not run on TradingView under both of those
        /// rules. The two sources disagree, so it stays refused until it is measured on TradingView.</summary>
        public static PineArray<string?> str_split(string? @string, string? separator)
        {
            @string ??= "";
            // An empty separator gives the characters, an empty string one empty part, and empty parts stay, at the start and
            // the end too (PyneCore t05_string test_001, measured on TradingView: split("abc", "") is ["a", "b", "c"],
            // split("", "") is [""], split(",a,", ",") is ["", "a", ""]).
            if (string.IsNullOrEmpty(separator))
                return @string.Length == 0 ? new PineArray<string?>(new string?[] { "" }) : new PineArray<string?>(@string.Select(ch => (string?)ch.ToString()));
            return new PineArray<string?>(@string.Split(separator));
        }

        public static double str_tonumber(string? @string)
        {
            if (@string is null)
                return double.NaN;
            return double.TryParse(@string.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : double.NaN;
        }

        /// <summary>str.match(): the first match anywhere in the source (the reference's example finds "NASDAQ:AAPL" in
        /// "It's time to sell some NASDAQ:AAPL!"), else ""; an na source or regex is "".</summary>
        public static string str_match(string? source, string? regex)
        {
            Match m;
            try
            {
                m = Regex.Match(source ?? "", regex ?? "");
            }
            catch (ArgumentException e)
            {
                // A pattern .NET cannot parse: TradingView's handling (another regex dialect, or an error) is not measured.
                throw new PineNotSupportedException($"str.match() with the pattern '{regex}' ({e.Message})");
            }
            return m.Success ? m.Value : "";
        }

        /// <summary>str.format(): the placeholders {N}, {N,number}, {N,number,pattern|integer|percent|currency} and
        /// {N,date|time,pattern}; '' is a quote, text in quotes is literal (Java MessageFormat's syntax, as the
        /// reference describes). A placeholder that is not closed stops the script, and so does a number format for something
        /// that is not a number (measured on TradingView, Tealstreet/tealscript-oracle, v6, log.*() too). So does a
        /// placeholder whose N is not a plain number ("{{0}}", "{0 ,number}"); an N without an argument is written as "{N}", a
        /// quote that is not closed quotes the rest, and '}' outside a placeholder is a text (PyneCore t05_string test_014,
        /// measured on TradingView).</summary>
        public static string str_format(PineContext C, string? formatString, params object?[] args)
        {
            // An na pattern is the na string "" (PyneCore lib/string.py, measured on TradingView: the Technical Ratings
            // idiom str.format(str.repeat("\n", 0) + "{0}", 5) is "5").
            if (formatString is null)
                return "";
            var sb = new StringBuilder();
            int i = 0;
            bool quoted = false;
            while (i < formatString.Length)
            {
                char ch = formatString[i];
                if (ch == '\'')
                {
                    if (i + 1 < formatString.Length && formatString[i + 1] == '\'')
                    {
                        sb.Append('\'');
                        i += 2;
                        continue;
                    }
                    quoted = !quoted;
                    i++;
                    continue;
                }
                if (ch == '{' && !quoted)
                {
                    int close = ClosingBrace(formatString, i);
                    // The style stays as written: MessageFormat drops only the spaces before the type, so a DecimalFormat
                    // pattern keeps a leading space (PyneCore lib/string.py format, as Java's applyPattern).
                    var parts = formatString.Substring(i + 1, close - i - 1).Split(',', 3);
                    if (!int.TryParse(parts[0], NumberStyles.None, CultureInfo.InvariantCulture, out int n))
                        throw new PineRuntimeException($"can't parse argument number: {parts[0]}");
                    if (n < args.Length)
                        sb.Append(FormatArgument(C, args[n], parts.Length > 1 && parts[1].Trim() is { Length: > 0 } type ? type : null, parts.Length > 2 ? parts[2] : null));
                    else
                        sb.Append('{').Append(n).Append('}');
                    i = close + 1;
                    continue;
                }
                sb.Append(ch);
                i++;
            }
            return sb.ToString();
        }

        // The '}' that closes the placeholder opened at `open`: braces inside it nest, quoted ones do not count.
        private static int ClosingBrace(string pattern, int open)
        {
            int depth = 0;
            bool quoted = false;
            for (int i = open; i < pattern.Length; i++)
            {
                if (pattern[i] == '\'')
                    quoted = !quoted;
                else if (!quoted && pattern[i] == '{')
                    depth++;
                else if (!quoted && pattern[i] == '}' && --depth == 0)
                    return i;
            }
            throw new PineRuntimeException("Unmatched braces in the pattern.");
        }

        // An na string comes as "" (the generated code), so null is another na.
        private static string FormatArgument(PineContext C, object? value, string? type, string? style)
        {
            // Numbers are Java's DecimalFormat (NumberText.Format): {N} and {N,number} with MessageFormat's '#,##0.###',
            // the integer style '#,##0', percent and currency, or the pattern as written (PyneCore t05_string test_018,
            // measured: {0} of 1234.5678 is 1,234.568, {0,number,integer} of 1234567.5 is 1,234,568).
            if (value is double d)
            {
                switch (type?.ToLowerInvariant())
                {
                    case null:
                        return NumberText.Format(d, NumberText.MessageNumber);
                    case "number":
                        return style?.Trim().ToLowerInvariant() switch
                        {
                            null or "" => NumberText.Format(d, NumberText.MessageNumber),
                            "integer" => NumberText.Format(d, "#,##0"),
                            "percent" => NumberText.FormatPercent(d),
                            "currency" => NumberText.FormatCurrency(d),
                            _ => NumberText.Format(d, style!),
                        };
                    case "date" or "time":
                        // UTC, never another zone (user manual v6, Concepts / Strings: "It uses UTC+0 exclusively").
                        return PineTimeText.Format(d, DateStyle(type!, style), TimeZoneInfo.Utc, "of str.format()");
                    default:
                        throw new PineNotSupportedException($"str.format() with the format type '{type}' (not measured)");
                }
            }
            if (value is not null && string.Equals(type, "number", StringComparison.OrdinalIgnoreCase))
                throw new PineRuntimeException("Cannot format given Object as a Number");
            // MessageFormat prints an array as Java's List.toString: a float element as Java's Double.toString (1.0), an
            // int element as its digits (PyneCore test_018, measured); the generated code marks an array<int>.
            if (value is PineIntElements ints)
            {
                if (ints.Array is null)
                    return FormatValue(null);
                return "[" + string.Join(", ", ints.Array.Items.Select(v => double.IsNaN(v)
                    ? throw new PineNotSupportedException("str.format() of an array<int> with an na element (its text is not measured)")
                    : ((long)v).ToString(CultureInfo.InvariantCulture))) + "]";
            }
            if (value is PineArray<string?> strings)
                return "[" + string.Join(", ", strings.Items.Select(FormatElement)) + "]";
            if (value is System.Collections.IEnumerable e && value is not string)
                return "[" + string.Join(", ", e.Cast<object?>().Select(x => x is double dx ? NumberText.JavaDouble(dx) : FormatValue(x))) + "]";
            return FormatValue(value);
        }

        // MessageFormat's named styles are those of Java's DateFormat in the US locale; without a style it is the medium one.
        // They are Java's documented patterns, not measured on TradingView. The two time styles that name the zone are refused.
        private static string DateStyle(string type, string? style)
        {
            bool date = type.Equals("date", StringComparison.OrdinalIgnoreCase);
            return style?.Trim().ToLowerInvariant() switch
            {
                null or "" or "medium" => date ? "MMM d, yyyy" : "h:mm:ss a",
                "short" => date ? "M/d/yy" : "h:mm a",
                "long" when date => "MMMM d, yyyy",
                "full" when date => "EEEE, MMMM d, yyyy",
                "long" or "full" => throw new PineNotSupportedException($"str.format() with the style 'time,{style!.Trim()}' (the name of the zone is not measured)"),
                _ => style!,
            };
        }

        /// <summary>An array&lt;int&gt; argument of str.format() (the generated code marks it; its elements are doubles at
        /// run time).</summary>
        public sealed class PineIntElements
        {
            public PineArray<double>? Array;
        }

        public static PineIntElements IntElements(PineArray<double>? array) => new PineIntElements { Array = array };

        /// <summary>str.format_time(): Java's SimpleDateFormat (<see cref="PineTimeText"/>) in the exchange time zone or the
        /// given one. An na time formats as 0, the epoch (PyneCore lib/string.py, measured on TradingView in v5 and v6:
        /// "1970-01-01 00:00:00.000" in UTC, and the result is not na).</summary>
        public static string str_format_time(PineContext C, double time, string? format = "yyyy-MM-dd'T'HH:mm:ssZ", string? timezone = null) =>
            PineTimeText.Format(time, format ?? "yyyy-MM-dd'T'HH:mm:ssZ", ZoneOf(C, timezone),
                string.IsNullOrEmpty(timezone) ? C.Symbol.Timezone : timezone.Trim());

        // --- colors ----------------------------------------------------------------------------------------------

        // Measured on TradingView (Tealstreet/tealscript-oracle, 30.12.2026, v5 and v6), about 45 scripts:
        // * color.new and color.rgb of constants cut the channels to 0..255 and color.new drops the fraction of the
        //   transparency (12.9 is 12, 99.5 is 99); the emitter calls the _const methods for them.
        // * With a series argument the transparency keeps its fraction until it becomes the opacity byte, and a channel
        //   outside 0..255 runs over into the others: the color is red | green << 8 | blue << 16 | opacity << 24, so a
        //   red of 256 is red 0 and one more green, a red of -1 makes every channel 255.
        // * An na channel is 0 and the color is not na (PyneCore t09_color test_075, measured on TradingView).
        public static PineColor color_new(PineColor color, double transp) =>
            color.IsNa ? PineColor.Na : new PineColor(color.R, color.G, color.B, transp);

        public static PineColor color_new_const(PineColor color, double transp) =>
            color_new(color, double.IsNaN(transp) ? transp : Math.Truncate(transp));

        public static PineColor color_rgb(double red, double green, double blue, double transp = 0)
        {
            static int Bits(double channel) => double.IsNaN(channel) ? 0 : (int)channel;
            int bits = Bits(red) | Bits(green) << 8 | Bits(blue) << 16 | new PineColor(0, 0, 0, transp).A << 24;
            return PineColor.FromBytes((byte)bits, (byte)(bits >> 8), (byte)(bits >> 16), (byte)(bits >> 24));
        }

        public static PineColor color_rgb_const(double red, double green, double blue, double transp = 0) =>
            new PineColor(red, green, blue, transp);

        // The channels of an na color are 0, 0, 0 and the transparency 100 (measured, v6).
        public static double color_r(PineColor color) => color.R;
        public static double color_g(PineColor color) => color.G;
        public static double color_b(PineColor color) => color.B;
        public static double color_t(PineColor color) => color.T;

        /// <summary>color.from_gradient(): the color between the two at the value's position, clamped to the ends.
        /// Measured on TradingView (as above and PyneCore t09_color test_052; 0 of 719 gradients differ, and only with the
        /// two products of Mix): the channels are interpolated multiplied by
        /// their opacity and divided by the interpolated one, fractions dropped; an na color counts as transparent
        /// black, so half way from na to #FF0000 is #FF00007F. Equal ends or an na value have no position and give
        /// transparent black, which is not na.</summary>
        public static PineColor color_from_gradient(double value, double bottom_value, double top_value, PineColor bottom_color, PineColor top_color)
        {
            double f = (Math.Max(bottom_value, Math.Min(top_value, value)) - bottom_value) / (top_value - bottom_value);
            if (double.IsNaN(f))
                return PineColor.FromBytes(0, 0, 0, 0);
            double Mix(double a, double b) => a * (1 - f) + b * f;
            double lo = bottom_color.A / 255.0, hi = top_color.A / 255.0, opacity = Mix(bottom_color.A, top_color.A);
            if (!(opacity > 0))
                return PineColor.FromBytes(0, 0, 0, 0);
            byte Channel(double a, double b) => (byte)Math.Clamp(Mix(a * lo, b * hi) / (opacity / 255), 0, 255);
            return PineColor.FromBytes(Channel(bottom_color.R, top_color.R), Channel(bottom_color.G, top_color.G),
                Channel(bottom_color.B, top_color.B), (byte)opacity);
        }

        // --- time --------------------------------------------------------------------------------------------------

        /// <summary>The time zone a time zone argument names: empty, the chart's; otherwise the same for every
        /// context, so it is resolved once per string (an IANA name costs Windows a lookup through ICU on every
        /// TimeZoneInfo.FindSystemTimeZoneById: a published session indicator spent most of its 30 s there).</summary>
        internal static TimeZoneInfo ZoneOf(PineContext C, string? timezone) =>
            string.IsNullOrEmpty(timezone) ? C.Zone : s_zones.GetOrAdd(timezone, ParseZone);

        private static readonly System.Collections.Concurrent.ConcurrentDictionary<string, TimeZoneInfo> s_zones = new(StringComparer.Ordinal);

        private static TimeZoneInfo ParseZone(string timezone)
        {
            string tz = timezone.Trim();
            var m = Regex.Match(tz, @"^(?:UTC|GMT)?\s*([+-])(\d{1,2}):?(\d{2})?$");
            // "UTC0" is UTC+0 in the user manual (Concepts / Time, "timestamp()").
            if (m.Success || tz is "UTC" or "GMT" or "UTC0")
            {
                if (!m.Success)
                    return TimeZoneInfo.Utc;
                int h = int.Parse(m.Groups[2].Value, CultureInfo.InvariantCulture);
                int mi = m.Groups[3].Success ? int.Parse(m.Groups[3].Value, CultureInfo.InvariantCulture) : 0;
                var off = new TimeSpan(h, mi, 0);
                if (m.Groups[1].Value == "-")
                    off = -off;
                return TimeZoneInfo.CreateCustomTimeZone(tz, off, tz, tz);
            }
            return PineContext.FindZone(tz);
        }

        // The calendar fields of a time; those of an na time are the epoch's, never na (PyneCore t03_time test_020, measured on
        // TradingView: year(na) is 1969 in New York and 1970 in UTC, hour(na, "Asia/Kolkata") is 5) [CALENDAR].
        private static DateTime LocalOf(PineContext C, double time, string? timezone) =>
            PineDates.FieldsOf(time, ZoneOf(C, timezone)).Local;

        public static double year(PineContext C, double time, string? timezone = null)
        {
            var (local, years) = PineDates.FieldsOf(time, ZoneOf(C, timezone));
            return local.Year + years;
        }

        public static double month(PineContext C, double time, string? timezone = null) => LocalOf(C, time, timezone).Month;
        public static double dayofmonth(PineContext C, double time, string? timezone = null) => LocalOf(C, time, timezone).Day;
        public static double dayofweek(PineContext C, double time, string? timezone = null) => (int)LocalOf(C, time, timezone).DayOfWeek + 1;
        public static double hour(PineContext C, double time, string? timezone = null) => LocalOf(C, time, timezone).Hour;
        public static double minute(PineContext C, double time, string? timezone = null) => LocalOf(C, time, timezone).Minute;
        public static double second(PineContext C, double time, string? timezone = null) => LocalOf(C, time, timezone).Second;
        public static double weekofyear(PineContext C, double time, string? timezone = null) => ISOWeek.GetWeekOfYear(LocalOf(C, time, timezone));

        /// <summary>timestamp(timezone, year, month, day, hour, minute, second): milliseconds since 1970 UTC; a value out of
        /// its range rolls over (month 13 is January of the next year), na is 0, and the year has no bound
        /// [CALENDAR].</summary>
        public static double timestamp(PineContext C, string? timezone, double year, double month, double day, double hour = 0, double minute = 0, double second = 0) =>
            PineDates.ToUtc(ZoneOf(C, timezone), year, month, day, hour, minute, second);

        public static double timestamp(PineContext C, double year, double month, double day, double hour = 0, double minute = 0, double second = 0) =>
            timestamp(C, null, year, month, day, hour, minute, second);

        /// <summary>timestamp(dateString): the forms of <see cref="DateString"/> (the reference's RFC 2822 and ISO 8601
        /// forms and the readings PyneSys measured on TradingView); a string of another form is refused.</summary>
        public static double timestamp(PineContext C, string? dateString)
        {
            if (dateString is null)
                return double.NaN;
            if (PineAssumptions.Active && DateString.Parse(dateString) is null
                && DateTimeOffset.TryParse(dateString, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var read)
                && PineAssumptions.Take($"timestamp() reads the date '{dateString}' as {read.UtcDateTime:yyyy-MM-dd HH:mm} UTC"))
                return read.ToUnixTimeMilliseconds();
            return DateString.Parse(dateString) is { } time
                ? time.ToUnixTimeMilliseconds()
                : throw new PineNotSupportedException($"timestamp() of the date '{dateString}' (TradingView's reading of this form is not measured yet)");
        }

        // --- timeframes and tickers ----------------------------------------------------------------------------------

        public static double timeframe_in_seconds(PineContext C, string? timeframe = null)
        {
            var tf = string.IsNullOrEmpty(timeframe) ? C.Timeframe : PineTimeframe.Parse(timeframe);
            return tf.Seconds;
        }

        public static string? timeframe_from_seconds(double seconds) =>
            double.IsNaN(seconds) ? null : PineTimeframe.FromSeconds(Math.Truncate(seconds));

        // A ticker id with a session or an adjustment carries them in a JSON object after "=" (our own form; the
        // reference manual does not show TradingView's string), so request.security() sees what was asked for and
        // refuses data it does not have instead of ignoring the modifier.
        // An na prefix or symbol is empty text (measured on TradingView by PyneSys, PyneCore t05_string test_021:
        // ticker.new(na, na) is ":", the others give "").
        // backadjustment and settlement_as_close select how continuous futures data is built; a run has only the chart's
        // bars, so anything but inherit is refused.
        public static string ticker_new(string? prefix, string? ticker, string? session = null, string? adjustment = null,
            string? backadjustment = null, string? settlement_as_close = null)
        {
            CheckFuturesModifiers("ticker.new", backadjustment, settlement_as_close);
            return TickerWith(prefix + ":" + ticker, session, adjustment);
        }
        public static string? ticker_modify(string? tickerid, string? session = null, string? adjustment = null,
            string? backadjustment = null, string? settlement_as_close = null)
        {
            CheckFuturesModifiers("ticker.modify", backadjustment, settlement_as_close);
            var (symbol, oldSession, oldAdjustment) = ParseTickerId(tickerid);
            return TickerWith(symbol, session ?? oldSession, adjustment ?? oldAdjustment);
        }
        public static string ticker_standard(PineContext C) => C.syminfo_tickerid;
        public static string ticker_standard(PineContext C, string? symbol) => ParseTickerId(symbol).Symbol;
        public static string? ticker_inherit(string? from_tickerid, string? symbol)
        {
            var (_, session, adjustment) = ParseTickerId(from_tickerid);
            return TickerWith(symbol ?? "", session, adjustment);
        }

        static void CheckFuturesModifiers(string fn, string? backadjustment, string? settlement_as_close)
        {
            if (backadjustment is not null && backadjustment != "inherit" || settlement_as_close is not null && settlement_as_close != "inherit")
                throw new PineNotSupportedException($"{fn}(backadjustment=..., settlement_as_close=...) other than inherit (the run has only the chart's bars)");
        }

        static string TickerWith(string symbol, string? session, string? adjustment)
        {
            if (string.IsNullOrEmpty(session) && string.IsNullOrEmpty(adjustment))
                return symbol;
            var parts = new List<string>();
            if (!string.IsNullOrEmpty(adjustment))
                parts.Add("\"adjustment\":\"" + adjustment + "\"");
            if (!string.IsNullOrEmpty(session))
                parts.Add("\"session\":\"" + session + "\"");
            parts.Add("\"symbol\":\"" + symbol + "\"");
            return "={" + string.Join(",", parts) + "}";
        }

        /// <summary>The symbol, session and adjustment of a ticker id (plain or the JSON form of ticker.new).</summary>
        public static (string Symbol, string? Session, string? Adjustment) ParseTickerId(string? tickerid)
        {
            if (tickerid is null || !tickerid.StartsWith("={", StringComparison.Ordinal))
                return (tickerid ?? "", null, null);
            using var doc = System.Text.Json.JsonDocument.Parse(tickerid.Substring(1));
            string? Field(string name) => doc.RootElement.TryGetProperty(name, out var v) ? v.GetString() : null;
            return (Field("symbol") ?? "", Field("session"), Field("adjustment"));
        }
        public static string ticker_heikinashi(string? symbol) => "heikinashi:" + symbol;
        public static string ticker_renko(string? symbol, string? style, double param, bool request_wicks = false, string? source = "close") => "renko:" + symbol;
        public static string ticker_linebreak(string? symbol, double number_of_lines) => "linebreak:" + symbol;
        public static string ticker_kagi(string? symbol, double reversal) => "kagi:" + symbol;
        public static string ticker_pointfigure(string? symbol, string? source, string? style, double param, double reversal) => "pointfigure:" + symbol;

        // syminfo.prefix() and syminfo.ticker() take a symbol apart at its first colon: a symbol without one has neither
        // part, and a chart type's ticker answers for its symbol (measured on TradingView by PyneSys, PyneCore
        // t20_script_runner test_010).
        public static string syminfo_prefix(string? symbol) => Parts(symbol).Prefix;
        public static string syminfo_ticker(string? symbol) => Parts(symbol).Ticker;

        static (string Prefix, string Ticker) Parts(string? tickerid)
        {
            string symbol = ParseTickerId(tickerid).Symbol;
            foreach (string type in s_chartTypes)
                if (symbol.StartsWith(type, StringComparison.Ordinal))
                    symbol = symbol.Substring(type.Length);
            int i = symbol.IndexOf(':');
            return i < 0 ? ("", "") : (symbol.Substring(0, i), symbol.Substring(i + 1));
        }

        private static readonly string[] s_chartTypes = { "heikinashi:", "renko:", "linebreak:", "kagi:", "pointfigure:" };

        // --- runtime, logs, alerts ------------------------------------------------------------------------------------

        public static void runtime_error(PineContext C, string? message)
        {
            // the summary some scripts print this way; everything the strategy does is done by then
            if (PineAssumptions.Active && C.barstate_islast && PineAssumptions.Take("runtime.error on the last bar is a message"))
                return;
            throw new PineRuntimeException(message ?? "runtime.error");
        }

        public static void log_info(PineContext C, string? message) => C.Log("info", message);
        public static void log_warning(PineContext C, string? message) => C.Log("warning", message);
        public static void log_error(PineContext C, string? message) => C.Log("error", message);
        public static void log_info(PineContext C, string? formatString, object? arg0, params object?[] arg1) => C.Log("info", str_format(C, formatString, new[] { arg0 }.Concat(arg1).ToArray()));
        public static void log_warning(PineContext C, string? formatString, object? arg0, params object?[] arg1) => C.Log("warning", str_format(C, formatString, new[] { arg0 }.Concat(arg1).ToArray()));
        public static void log_error(PineContext C, string? formatString, object? arg0, params object?[] arg1) => C.Log("error", str_format(C, formatString, new[] { arg0 }.Concat(arg1).ToArray()));

        public static void alert(PineContext C, string? message, string? freq = "once_per_bar")
        {
            if (C.IsSecurity)
                return;
            // Measured on TradingView, helenananaa/pine-compat-runtime (MIT, docs/evidence, "alert" 39), v5 and v6.
            if (freq is not ("all" or "once_per_bar" or "once_per_bar_close"))
                throw new PineRuntimeException($"Invalid value of the 'freq' argument ('{freq}') in the 'alert' function.");
            // TradingView fires no alert on a historical bar, so this list is the run's own record of the calls; a call
            // in an execution calc_on_order_fills repeats after a fill (PineRunner.Execute) is kept and marked as such.
            C.Out.Alerts.Add(C.Stamp() + (C.InOrderFillPass ? " (execution after an order fill) " : " ") + message);
        }

        public static void alertcondition(PineContext C, bool condition, string? title = null, string? message = null, string? freq = null)
        {
            if (condition && !C.IsSecurity)
                C.Out.AlertConditionHits++;
        }

        /// <summary>max_bars_back(): the history buffers of this runtime are unbounded, so it changes nothing.</summary>
        public static void max_bars_back(object? var, double num) { }
    }

    public sealed partial class PineContext
    {
        private Random? _rng;

        /// <summary>True while an execution of the bar runs that calc_on_order_fills repeats after a fill and
        /// TradingView then discards (PineRunner.Execute).</summary>
        internal bool InOrderFillPass;

        /// <summary>What such an execution does outside the script's own state (a log line, an alert, the random
        /// sequence) is not rolled back, and what TradingView keeps of it is not measured: refused.</summary>
        internal void RefuseInOrderFillPass(string what)
        {
            if (InOrderFillPass && !PineAssumptions.Take($"{what} in an execution after a fill changes nothing"))
                throw new PineNotSupportedException($"{what} in an execution that strategy(calc_on_order_fills=true) repeats after a fill (not measured)");
        }

        /// <summary>The numbers of math.random() without a seed.</summary>
        internal Random Unseeded => _rng ??= new Random(0x5EED);

        public string Stamp() => DateTime.UnixEpoch.AddMilliseconds(Bars.Time[Bar]).ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture) + "Z";

        public void Log(string level, string? message)
        {
            if (IsSecurity)
                return;
            RefuseInOrderFillPass($"log.{level}()");
            string line = $"[{Stamp()}] [{level}] {message}";
            Out.Logs.Add(line);
            Out.LogSink?.Invoke(line);
        }

        // --- inputs: the run's value for the input's key, else its default ---------------------------------------

        public T Input<T>(string key, T defval)
        {
            if (!InputValues.TryGetValue(key, out var v))
                return defval;
            return (T)ConvertInput(v, typeof(T))!;
        }

        private static object? ConvertInput(object? v, Type t)
        {
            if (v is null)
                return t == typeof(double) ? double.NaN : null;
            if (t.IsInstanceOfType(v))
                return v;
            if (t == typeof(double))
                return Convert.ToDouble(v, CultureInfo.InvariantCulture);
            if (t == typeof(bool))
                return v is string s ? s.Equals("true", StringComparison.OrdinalIgnoreCase) : Convert.ToBoolean(v, CultureInfo.InvariantCulture);
            if (t == typeof(string))
                return Convert.ToString(v, CultureInfo.InvariantCulture);
            if (t == typeof(PineColor) && v is string hex)
                return PineColor.FromHex(hex);
            return v;
        }

        /// <summary>input.symbol(): the reference manual describes its value as "a ticker identifier representing the
        /// chosen symbol and exchange", so a value without an exchange prefix (the default "SPY") stands for the
        /// symbol TradingView's symbol search finds for it. This run knows only its own symbols: a bare ticker that is
        /// the ticker of the chart's symbol or of exactly one feed's becomes that symbol's ticker identifier
        /// ("AMEX:SPY"); any other is refused, never guessed. Not measured on TradingView yet.</summary>
        public string InputSymbol(string key, string defval)
        {
            var value = Input(key, defval);
            if (string.IsNullOrEmpty(value) || value.Contains(':'))
                return value;
            var found = new List<PineSymbol>();
            void Add(PineSymbol s)
            {
                if (s.Ticker == value && !found.Any(f => f.TickerId == s.TickerId))
                    found.Add(s);
            }
            Add(Chart.Symbol);
            if (Feeds is { } feeds)
                foreach (var feed in feeds.All)
                    Add(feed.Symbol);
            if (found.Count == 1)
                return found[0].TickerId;
            // The aliases of a feed are names of its symbol by the run's own word: [ASSUME] takes them for a bare ticker too.
            if (PineAssumptions.Active && found.Count == 0)
            {
                var named = Feeds?.All.FirstOrDefault(f => f.Aliases.Contains(value));
                if (PineAssumptions.Take(named is null ? $"input.symbol '{value}' names no symbol of this run" : $"input.symbol '{value}' is {named.Symbol.TickerId}"))
                    return named?.Symbol.TickerId ?? value;
            }
            throw new PineNotSupportedException($"input.symbol '{value}' without an exchange prefix ("
                + (found.Count == 0 ? "no symbol of this run has that ticker" : "more than one symbol of this run has that ticker")
                + "; TradingView resolves it with its symbol search)");
        }

        /// <summary>input.source(): the run may name another built-in source ("open", "hl2", ...).</summary>
        public double InputSource(string key, double defval)
        {
            if (!InputValues.TryGetValue(key, out var v) || v is not string name)
                return defval;
            return name switch
            {
                "open" => open,
                "high" => high,
                "low" => low,
                "close" => close,
                "volume" => volume,
                "hl2" => hl2,
                "hlc3" => hlc3,
                "ohlc4" => ohlc4,
                "hlcc4" => hlcc4,
                _ => throw new PineRuntimeException($"input.source: '{name}' is not a built-in source"),
            };
        }
    }
}
