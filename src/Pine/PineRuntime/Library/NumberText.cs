/*
MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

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

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// TradingView's two number formatters, as PyneSys measured them on TradingView (PyneCore lib/string.py and its
    /// tests t01_lib/t05_string test_012, test_013 and test_018, probes on CAPITALCOM:EURUSD 60 with run-time doubles).
    /// <para>Both start from the shortest decimal that reads back as the same double (Java's Double.toString), never
    /// from the double's binary expansion: a mask with enough places prints every one of those digits (0.1 + 0.2 under
    /// twenty places is 0.30000000000000004), and nothing beyond them.</para>
    /// <para>str.tostring (the chart formatter) rounds those digits half up and never signs a result without a non-zero
    /// digit (-0.001 with '#.##' is 0). str.format is Java's DecimalFormat: a tie on the digits is decided on the
    /// double's exact value and an exact tie goes to the even digit (2.675 with '#.##' is 2.67), a lone 5 right below
    /// the rounding place of a value under 1e-3 rounds down (0.0005 with three places is 0), and the sign stays on a
    /// zero result (-0.001 with '#.##' is -0).</para>
    /// <para>A pattern form nobody measured is refused: unquoted '%', per mille, currency sign or exponent in a
    /// pattern, a pattern without an integer digit, and for str.tostring a fraction that mixes '0' and '#' or a decimal
    /// point without a fraction digit.</para>
    /// </summary>
    public static class NumberText
    {
        /// <summary>MessageFormat's default number style, used by {0} and {0,number} (measured: 1234.5678 prints
        /// 1,234.568).</summary>
        public const string MessageNumber = "#,##0.###";

        private enum Rounding { HalfUp, DecimalFormat }

        // --- str.tostring ----------------------------------------------------------------------------------------

        /// <summary>
        /// str.tostring(x) without a format: Java's DecimalFormat with ten optional decimals (measured: 3.5e-10 is
        /// 0.0000000003, 5e-11 is 0), plain strictly between 1e-21 and 1e21 and exponential outside (1E21,
        /// 1.2345678901E-25). na and the infinities print NaN; a result without a non-zero digit carries no sign.
        /// </summary>
        public static string ToStringDefault(double x)
        {
            if (!double.IsFinite(x))
                return "NaN";
            double m = Math.Abs(x);
            if (m == 0)
                return "0";
            string sign = x < 0 ? "-" : "";
            var (digits, point) = Shortest(m);
            if (m > 1e-21 && m < 1e21)
            {
                var (integer, fraction) = Fixed(digits, point, 10, Rounding.DecimalFormat, m);
                fraction = fraction.TrimEnd('0');
                string text = fraction.Length > 0 ? integer + "." + fraction : integer;
                return text == "0" ? "0" : sign + text;
            }
            // Exponential: ten optional decimals of the mantissa, decided like the plain form (9.99999999999e21 is 1E22).
            int exponent = point - 1;
            string n = RoundDigits(digits, 1, 10, Rounding.DecimalFormat, m, digits, point);
            if (n.Length > 11)
            {
                exponent++;
                n = n.Substring(0, 11);
            }
            string mantissa = n.Substring(1).TrimEnd('0');
            return sign + n[0] + (mantissa.Length > 0 ? "." + mantissa : "") + "E" + exponent.ToString(CultureInfo.InvariantCulture);
        }

        /// <summary>
        /// Java's Double.toString on the shortest digits, as str.format() prints a float element of an array argument
        /// (PyneCore t05_string test_018, measured: [1.0, 2.5, 1234.5678, 1.0E21, -0.0, 0.3333333333333333, 5.0E-4]
        /// and NaN): plain from 1e-3 to below 1e7 with at least one decimal, else d.dddE&lt;n&gt;. TradingView's JVM
        /// predates JDK 19, whose Double.toString gives a few values longer digits (PyneSys: 5e-324 prints 4.9E-324);
        /// the subnormal numbers are refused, as are the infinities (not measured).
        /// </summary>
        public static string JavaDouble(double x)
        {
            if (double.IsNaN(x))
                return "NaN";
            if (double.IsInfinity(x))
                throw new PineNotSupportedException("str.format() of an array with an infinite element (its text is not measured)");
            double m = Math.Abs(x);
            string sign = x < 0 || x == 0 && double.IsNegative(x) ? "-" : "";
            if (m == 0)
                return sign + "0.0";
            if (m < 2.2250738585072014E-308)
                throw new PineNotSupportedException("str.format() of an array with a subnormal element (TradingView's Java prints other digits, PyneSys)");
            var (digits, point) = Shortest(m);
            if (m >= 1e-3 && m < 1e7)
            {
                if (point <= 0)
                    return sign + "0." + new string('0', -point) + digits;
                if (point >= digits.Length)
                    return sign + digits + new string('0', point - digits.Length) + ".0";
                return sign + digits.Substring(0, point) + "." + digits.Substring(point);
            }
            return sign + digits[0] + "." + (digits.Length > 1 ? digits.Substring(1) : "0") + "E"
                + (point - 1).ToString(CultureInfo.InvariantCulture);
        }

        /// <summary>
        /// str.tostring(x, format): the default without a format, format.mintick, format.percent and format.volume as
        /// measured, or a digit mask. format.price and format.inherit print a number in a way nobody measured and are
        /// refused (their na and infinities print NaN, measured).
        /// </summary>
        public static string ToString(double x, string? format, double mintick)
        {
            switch (format)
            {
                case null:
                    return ToStringDefault(x);
                case "mintick":
                    return Mintick(x, mintick);
                case "percent":
                    // The unscaled value with two decimals (measured: 0.5 is 0.50%, na is NaN%).
                    return (double.IsFinite(x) ? Mask(x, "0.00") : "NaN") + "%";
                case "volume":
                    return Volume(x);
                case "price" or "inherit":
                    if (!double.IsFinite(x))
                        return "NaN";
                    if (PineAssumptions.Take($"str.tostring() with format.{format} prints the number without a format"))
                        return ToStringDefault(x);
                    throw new PineNotSupportedException($"str.tostring() with format.{format} (TradingView's digits are not measured)");
                default:
                    if (!double.IsFinite(x))
                        return "NaN";
                    if (!PineAssumptions.Active)
                        return Mask(x, format);
                    string plain = $"str.tostring() with the pattern '{format}' prints the number without a format";
                    if (PineAssumptions.Taken(plain))
                        return ToStringDefault(x);
                    try
                    {
                        return Mask(x, format);
                    }
                    catch (PineNotSupportedException) when (PineAssumptions.Take(plain))
                    {
                        return ToStringDefault(x);
                    }
            }
        }

        /// <summary>format.mintick: the value on whole ticks, the tick count rounded half away from zero in a Java long
        /// (it saturates: with a 0.00001 tick 1e16 prints 92233720368547.77000), printed with the tick's decimals
        /// (measured: 1.1 is 1.10000, -0.000001 is 0.00000). The infinities print as Infinity and -Infinity.</summary>
        private static string Mintick(double x, double tick)
        {
            if (double.IsNaN(x))
                return "NaN";
            if (double.IsInfinity(x))
                return x > 0 ? "Infinity" : "-Infinity";
            if (!(tick > 0) || double.IsInfinity(tick))
                throw new PineNotSupportedException("str.tostring() with format.mintick without the symbol's tick size");
            double ticks = x / tick, magnitude = Math.Abs(ticks), count;
            const double maxLong = 9.223372036854775807e18;
            if (!(magnitude < maxLong))
                count = maxLong;
            else
            {
                count = Math.Floor(magnitude);
                if (magnitude - count >= 0.5)
                    count += 1;
            }
            double value = Math.CopySign(count, ticks) * tick + 0.0;
            var (digits, point) = Shortest(tick);
            int decimals = Math.Max(0, digits.Length - point);
            return Mask(value, decimals > 0 ? "0." + new string('0', decimals) : "0");
        }

        /// <summary>format.volume: K, M, B or T picked on the raw magnitude, the quotient with up to three decimals,
        /// below 1000 a whole number (measured: 1234.5678 is 1.235K, 999999.9 is 1000K, 999.5 is 1000, 0.4 is 0); na
        /// prints NaN and an infinity NaNT.</summary>
        private static string Volume(double x)
        {
            if (double.IsNaN(x))
                return "NaN";
            if (double.IsInfinity(x))
                return "NaNT";
            double m = Math.Abs(x);
            if (m >= 1e12)
                return Mask(x / 1e12, "#.###") + "T";
            if (m >= 1e9)
                return Mask(x / 1e9, "#.###") + "B";
            if (m >= 1e6)
                return Mask(x / 1e6, "#.###") + "M";
            if (m >= 1e3)
                return Mask(x / 1e3, "#.###") + "K";
            return Mask(x, "#");
        }

        /// <summary>A finite number through a str.tostring digit mask.</summary>
        private static string Mask(double x, string mask)
        {
            x += 0.0;
            var pattern = Pattern.Parse(mask, chart: true);
            string text = Apply(x, pattern, Rounding.HalfUp, out bool zero);
            // A negative value rounded to zero prints through the positive subpattern, unsigned (measured: -0.4 with '#'
            // is 0, -0.0 with '#.00' is .00).
            return x < 0 && zero ? Apply(-x, pattern, Rounding.HalfUp, out _) : text;
        }

        // --- str.format --------------------------------------------------------------------------------------------

        /// <summary>A number through a DecimalFormat pattern (str.format's {N,number,pattern}, and the integer style
        /// '#,##0'): na prints NaN, an infinity the pattern's affixes around ∞.</summary>
        public static string Format(double x, string pattern)
        {
            if (double.IsNaN(x))
                return "NaN";
            var p = Pattern.Parse(pattern, chart: false);
            if (double.IsInfinity(x))
                return x < 0 ? p.NegativePrefix + "∞" + p.NegativeSuffix : p.Prefix + "∞" + p.Suffix;
            // Java's DecimalFormat multiplies the double by its multiplier before it rounds.
            return Apply(p.Percent ? x * 100 : x, p, Rounding.DecimalFormat, out _);
        }

        /// <summary>str.format's percent style: DecimalFormat '#,##0%', which scales by 100 (measured: 1234.5 is
        /// 123,450%).</summary>
        public static string FormatPercent(double x) => double.IsNaN(x) ? "NaN" : Format(x * 100, "#,##0") + "%";

        /// <summary>str.format's currency style for a value that is not negative: '$#,##0.00' (measured: an infinity is
        /// $∞). A negative amount prints differently by Java version, which is not measured, and is refused.</summary>
        public static string FormatCurrency(double x)
        {
            if (double.IsNaN(x))
                return "NaN";
            if ((x < 0 || x == 0 && double.IsNegative(x)) && PineAssumptions.Take("str.format() writes a negative amount as -$"))
                return "-" + Format(-x, "$#,##0.00");
            if (x < 0 || x == 0 && double.IsNegative(x))
                throw new PineNotSupportedException("str.format() of a negative number in the currency style (not measured)");
            return Format(x, "$#,##0.00");
        }

        // --- the digits ----------------------------------------------------------------------------------------------

        /// <summary>The shortest decimal that reads back as the same double, for a finite magnitude: its digits without
        /// leading and trailing zeros (empty for zero) and the position of the decimal point among them (0.0012 is "12"
        /// at -2, 43955417.45 is "4395541745" at 8).</summary>
        private static (string Digits, int Point) Shortest(double magnitude)
        {
            string r = magnitude.ToString("R", CultureInfo.InvariantCulture);
            int exponent = 0;
            int e = r.IndexOfAny(new[] { 'E', 'e' });
            if (e >= 0)
            {
                exponent = int.Parse(r.Substring(e + 1), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture);
                r = r.Substring(0, e);
            }
            int dot = r.IndexOf('.');
            string all = dot < 0 ? r : r.Remove(dot, 1);
            int point = (dot < 0 ? r.Length : dot) + exponent;
            int lead = 0;
            while (lead < all.Length && all[lead] == '0')
                lead++;
            all = all.Substring(lead).TrimEnd('0');
            return (all, all.Length == 0 ? 0 : point - lead);
        }

        /// <summary>The digits rounded to <paramref name="decimals"/> fraction digits: the integer part (at least "0")
        /// and exactly <paramref name="decimals"/> fraction digits.</summary>
        private static (string Integer, string Fraction) Fixed(string digits, int point, int decimals, Rounding rounding, double magnitude)
        {
            string n = RoundDigits(digits, point, decimals, rounding, magnitude, digits, point);
            if (n.Length <= decimals)
                n = new string('0', decimals - n.Length + 1) + n;
            string integer = n.Substring(0, n.Length - decimals).TrimStart('0');
            return (integer.Length == 0 ? "0" : integer, n.Substring(n.Length - decimals));
        }

        /// <summary>
        /// The digits (with the decimal point at <paramref name="point"/>) rounded to <paramref name="decimals"/>
        /// fraction digits, as the integer N with the value N × 10^-decimals ("" for zero). A DecimalFormat tie is
        /// decided on <paramref name="magnitude"/>'s exact value against its shortest digits
        /// (<paramref name="exactDigits"/> at <paramref name="exactPoint"/>).
        /// </summary>
        private static string RoundDigits(string digits, int point, int decimals, Rounding rounding, double magnitude, string exactDigits, int exactPoint)
        {
            int keep = point + decimals;
            if (keep >= digits.Length)
                return digits + new string('0', keep - digits.Length);
            if (keep < 0)
                return "";
            string kept = digits.Substring(0, keep), tail = digits.Substring(keep);
            bool up;
            if (rounding == Rounding.HalfUp || tail[0] != '5')
                up = tail[0] >= '5';
            else if (tail.Length > 1)
                up = true;
            else if (magnitude < 1e-3 && kept.TrimStart('0').Length == 0)
                // Java's DigitList reads a lone 5 below 1e-3 from the exponential spelling (5.0E-11) and sees no tie
                // (measured: 5e-11 with ten places and 0.0005 with three print 0, 0.05 with one prints 0.1).
                up = false;
            else
            {
                int c = CompareExact(magnitude, exactDigits, exactPoint);
                up = c > 0 || c == 0 && kept.Length > 0 && (kept[^1] - '0') % 2 == 1;
            }
            return up ? Increment(kept) : kept;
        }

        /// <summary>The sign of the double's exact binary value minus the decimal digits at the point.</summary>
        private static int CompareExact(double magnitude, string digits, int point)
        {
            long bits = BitConverter.DoubleToInt64Bits(magnitude);
            int biased = (int)((bits >> 52) & 0x7FF);
            long fraction = bits & 0xFFFFFFFFFFFFFL;
            BigInteger left = biased == 0 ? fraction : fraction | (1L << 52);
            int exponent2 = biased == 0 ? -1074 : biased - 1075;
            BigInteger right = BigInteger.Parse(digits, CultureInfo.InvariantCulture);
            if (exponent2 > 0)
                left <<= exponent2;
            else
                right <<= -exponent2;
            int exponent10 = point - digits.Length;
            if (exponent10 > 0)
                right *= BigInteger.Pow(10, exponent10);
            else
                left *= BigInteger.Pow(10, -exponent10);
            return left.CompareTo(right);
        }

        private static string Increment(string n)
        {
            var c = n.ToCharArray();
            for (int i = c.Length - 1; i >= 0; i--)
            {
                if (c[i] != '9')
                {
                    c[i]++;
                    return new string(c);
                }
                c[i] = '0';
            }
            return "1" + new string(c);
        }

        // --- patterns --------------------------------------------------------------------------------------------

        /// <summary>A number with a parsed pattern; <paramref name="zero"/> tells whether no non-zero digit was
        /// printed.</summary>
        private static string Apply(double x, Pattern p, Rounding rounding, out bool zero)
        {
            bool negative = x < 0 || x == 0 && double.IsNegative(x);
            double m = Math.Abs(x);
            var (digits, point) = Shortest(m);
            var (integer, fraction) = Fixed(digits, point, p.MaxFraction, rounding, m);
            zero = integer == "0" && fraction.TrimEnd('0').Length == 0;
            int cut = fraction.Length;
            while (cut > p.MinFraction && fraction[cut - 1] == '0')
                cut--;
            fraction = fraction.Substring(0, cut);
            if (p.MinInteger == 0 && integer == "0")
                integer = "";
            else if (integer.Length < p.MinInteger)
                integer = new string('0', p.MinInteger - integer.Length) + integer;
            if (p.Grouping > 0 && integer.Length > p.Grouping)
            {
                var sb = new StringBuilder();
                int head = integer.Length % p.Grouping;
                if (head > 0)
                    sb.Append(integer, 0, head);
                for (int i = head; i < integer.Length; i += p.Grouping)
                {
                    if (sb.Length > 0)
                        sb.Append(',');
                    sb.Append(integer, i, p.Grouping);
                }
                integer = sb.ToString();
            }
            string text = integer + (fraction.Length > 0 || p.PointShown ? "." + fraction : "");
            return negative ? p.NegativePrefix + text + p.NegativeSuffix : p.Prefix + text + p.Suffix;
        }

        /// <summary>A parsed number pattern: the positive subpattern's digits and both subpatterns' affixes (as Java
        /// does, the negative subpattern lends only its prefix and suffix; without one the negative prefix is '-' and the
        /// positive prefix).</summary>
        private sealed class Pattern
        {
            public string Prefix = "", Suffix = "", NegativePrefix = "", NegativeSuffix = "";
            public int MinInteger, MinFraction, MaxFraction, Grouping;
            public bool PointShown;
            /// <summary>An unquoted '%' (str.format() only): the number is multiplied by 100 first.</summary>
            public bool Percent;

            public static Pattern Parse(string pattern, bool chart)
            {
                string function = chart ? "str.tostring()" : "str.format()";
                var subpatterns = SplitSubpatterns(pattern);
                if (subpatterns.Count > 2)
                    throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (more than two subpatterns)");
                var (prefix, number, suffix, percent) = Cut(subpatterns[0], pattern, function, chart);
                var p = new Pattern { Prefix = prefix, Suffix = suffix, Percent = percent };
                p.ParseNumber(number, pattern, function, chart);
                if (subpatterns.Count == 2)
                {
                    var (negativePrefix, negativeNumber, negativeSuffix, negativePercent) = Cut(subpatterns[1], pattern, function, chart);
                    // Java takes the multiplier from either subpattern; a '%' in the negative one only is not measured.
                    if (negativePercent && !percent)
                        throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (a '%' in the negative subpattern only, not measured)");
                    // The chart formatter's use of a negative subpattern with other digits is not measured.
                    if (chart && negativeNumber != number)
                        throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (a negative subpattern with other digits)");
                    p.NegativePrefix = negativePrefix;
                    p.NegativeSuffix = negativeSuffix;
                }
                else
                {
                    p.NegativePrefix = "-" + prefix;
                    p.NegativeSuffix = suffix;
                }
                return p;
            }

            private void ParseNumber(string number, string pattern, string function, bool chart)
            {
                string Bad(string why) => $"{function} with the pattern '{pattern}' ({why})";
                int dot = number.IndexOf('.');
                string integer = dot < 0 ? number : number.Substring(0, dot);
                string fraction = dot < 0 ? "" : number.Substring(dot + 1);
                if (fraction.Contains('.') || fraction.Contains(','))
                    throw new PineNotSupportedException(Bad("a malformed digit pattern"));
                bool noInteger = integer.Replace(",", "").Length == 0;
                if (noInteger && (chart || fraction.Length == 0))
                    throw new PineNotSupportedException(Bad("no integer digit"));
                bool zeroSeen = false;
                foreach (char ch in integer)
                {
                    if (ch == '0')
                        zeroSeen = true;
                    else if (ch == '#' && zeroSeen)
                        throw new PineNotSupportedException(Bad("a malformed digit pattern"));
                }
                bool hashSeen = false;
                foreach (char ch in fraction)
                {
                    if (ch == '#')
                        hashSeen = true;
                    else if (hashSeen)
                        throw new PineNotSupportedException(Bad("a malformed digit pattern"));
                }
                MinInteger = integer.Count(c => c == '0');
                MinFraction = fraction.Count(c => c == '0');
                // Java's DecimalFormat reads ".##" as ".0#": it writes one digit at least (PyneCore t05_string test_014,
                // measured on TradingView: str.format("{0,number,'#'.##}", 1.234) is "#1.23").
                if (noInteger && MinFraction == 0)
                    MinFraction = 1;
                MaxFraction = fraction.Length;
                if (chart && MinFraction > 0 && MinFraction < MaxFraction)
                    throw new PineNotSupportedException(Bad("a fraction of required and optional digits, not measured"));
                if (dot >= 0 && MaxFraction == 0)
                {
                    if (chart)
                        throw new PineNotSupportedException(Bad("a decimal point without a fraction digit, not measured"));
                    PointShown = true;
                }
                int comma = integer.LastIndexOf(',');
                if (comma >= 0)
                {
                    Grouping = integer.Length - comma - 1;
                    if (Grouping == 0)
                        throw new PineNotSupportedException(Bad("a malformed grouping"));
                }
                // Java gives an all-'#' pattern one required integer digit (measured: 0.5 with '#.#' is 0.5, with '#.0'
                // .5; 0 with '#.##' is 0).
                if (MinInteger == 0 && MinFraction == 0)
                    MinInteger = 1;
            }

            /// <summary>The subpatterns between unquoted ';'.</summary>
            private static List<string> SplitSubpatterns(string pattern)
            {
                var result = new List<string>();
                bool quoted = false;
                int start = 0;
                for (int i = 0; i < pattern.Length; i++)
                {
                    if (pattern[i] == '\'')
                        quoted = !quoted;
                    else if (pattern[i] == ';' && !quoted)
                    {
                        result.Add(pattern.Substring(start, i - start));
                        start = i + 1;
                    }
                }
                result.Add(pattern.Substring(start));
                return result;
            }

            /// <summary>One subpattern cut into its literal prefix (quotes resolved), its digit pattern (the unquoted
            /// '#', '0', ',' and '.') and its literal suffix. For str.format() an unquoted '%' in the prefix or suffix
            /// is DecimalFormat's percent sign: the number is multiplied by 100 (the percent style is DecimalFormat's
            /// '#,##0%', measured: 1234.5 is 123,450%).</summary>
            private static (string Prefix, string Number, string Suffix, bool Percent) Cut(string subpattern, string pattern, string function, bool chart)
            {
                var prefix = new StringBuilder();
                var number = new StringBuilder();
                var suffix = new StringBuilder();
                bool percent = false;
                int stage = 0;
                bool quoted = false;
                for (int i = 0; i < subpattern.Length; i++)
                {
                    char ch = subpattern[i];
                    if (ch == '\'')
                    {
                        if (i + 1 < subpattern.Length && subpattern[i + 1] == '\'')
                        {
                            (stage == 0 ? prefix : suffix).Append('\'');
                            if (stage == 1)
                                stage = 2;
                            i++;
                            continue;
                        }
                        quoted = !quoted;
                        if (stage == 1)
                            stage = 2;
                        continue;
                    }
                    if (!quoted && ch is '#' or '0' or ',' or '.')
                    {
                        if (stage == 2)
                            throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (digits after the suffix)");
                        stage = 1;
                        number.Append(ch);
                        continue;
                    }
                    if (!quoted && ch == '%' && !chart)
                    {
                        // Java refuses a second one ("Too many percent/per mille characters"); TradingView's answer to
                        // that is not measured.
                        if (percent)
                            throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (two unquoted '%', not measured)");
                        percent = true;
                    }
                    else if (!quoted && (ch is '%' or '‰' or '¤' || ch == 'E' && stage == 1 || ch >= '1' && ch <= '9'))
                        throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (the unquoted '{ch}', not measured)");
                    if (stage == 1)
                        stage = 2;
                    (stage == 0 ? prefix : suffix).Append(ch);
                }
                if (number.Length == 0)
                    throw new PineNotSupportedException($"{function} with the pattern '{pattern}' (no digit pattern)");
                return (prefix.ToString(), number.ToString(), suffix.ToString(), percent);
            }
        }
    }
}
