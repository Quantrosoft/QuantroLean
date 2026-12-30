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
using System.Globalization;
using System.Numerics;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// TradingView's cash arithmetic for commissions, as PyneSys measured it (PyneCore lib/strategy _round_cash,
    /// _cash_sub, _book_commission, _apply_booking, _commission_share): every commission cash flow is the shortest
    /// decimal of a double rounded half up to ten significant digits (SuperTrend STRATEGY on BINANCE:BTCUSDT 30m: all 186
    /// netprofit steps; CommProbe3: 2830 of 2830 single orders bit-exact), and the differences and shares of booked
    /// amounts are taken in exact decimal arithmetic. A value is an exact decimal <see cref="Dec"/>: an integer times a
    /// power of ten.
    /// </summary>
    internal static class Cash
    {
        /// <summary>An exact decimal: <see cref="M"/> × 10^<see cref="E"/>.</summary>
        internal readonly struct Dec
        {
            public readonly BigInteger M;
            public readonly int E;

            public Dec(BigInteger m, int e)
            {
                M = m;
                E = e;
            }

            /// <summary>The shortest decimal that reads back as the double (Python's repr, .NET's "R").</summary>
            public static Dec Of(double x)
            {
                string r = x.ToString("R", CultureInfo.InvariantCulture);
                int exponent = 0;
                int e = r.IndexOfAny(new[] { 'E', 'e' });
                if (e >= 0)
                {
                    exponent = int.Parse(r.Substring(e + 1), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture);
                    r = r.Substring(0, e);
                }
                int dot = r.IndexOf('.');
                if (dot >= 0)
                {
                    exponent -= r.Length - dot - 1;
                    r = r.Remove(dot, 1);
                }
                return new Dec(BigInteger.Parse(r, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture), exponent);
            }

            public static Dec Of(BigInteger n) => new Dec(n, 0);

            /// <summary>The double nearest to the exact value (.NET parses decimal text correctly rounded).</summary>
            public double ToDouble() =>
                double.Parse(M.ToString(CultureInfo.InvariantCulture) + "E" + E.ToString(CultureInfo.InvariantCulture), NumberStyles.Float, CultureInfo.InvariantCulture);

            public static Dec operator +(Dec a, Dec b)
            {
                int e = Math.Min(a.E, b.E);
                return new Dec(a.M * BigInteger.Pow(10, a.E - e) + b.M * BigInteger.Pow(10, b.E - e), e);
            }

            public static Dec operator -(Dec a, Dec b) => a + new Dec(-b.M, b.E);

            public static Dec operator *(Dec a, Dec b) => new Dec(a.M * b.M, a.E + b.E);
        }

        /// <summary>A booked cash flow: the double's shortest decimal rounded half up to ten significant digits.</summary>
        public static double Round10(double amount)
        {
            if (amount == 0 || !double.IsFinite(amount))
                return amount;
            return RoundSignificant(Dec.Of(amount), 10, halfEven: false).ToDouble();
        }

        /// <summary>The exact decimal difference of two booked amounts, as a double (PyneCore _cash_sub: a double
        /// difference leaves dirt past the cash grid that the next rounding trips over).</summary>
        public static double Sub(double amount, double part)
        {
            if (!double.IsFinite(amount) || !double.IsFinite(part))
                return amount - part;
            return (Dec.Of(amount) - Dec.Of(part)).ToDouble();
        }

        /// <summary>The percent commission rate of one contract at a price: the exact decimal product price × percent ×
        /// 0.01 in Python's default context (28 digits, half even), as a double (PyneCore _book_commission, measured on
        /// CommProbe1/3/4: the rate takes no rounding of its own).</summary>
        public static double PercentRate(double price, double percent)
        {
            if (!double.IsFinite(price) || !double.IsFinite(percent))
                return price * percent * 0.01;
            var product = RoundSignificant(Dec.Of(price) * Dec.Of(percent), 28, halfEven: true);
            return RoundSignificant(product * new Dec(1, -2), 28, halfEven: true).ToDouble();
        }

        /// <summary>A share of a booked amount: amount × part / whole rounded half up to ten significant digits, in exact
        /// arithmetic (PyneCore _apply_booking and _commission_share).</summary>
        public static Dec Share(double amount, Dec part, Dec whole)
        {
            if (whole.M.IsZero)
                throw new PineNotSupportedException("a commission share of a zero quantity");
            var numerator = Dec.Of(amount) * part;
            return DivideSignificant(numerator, whole, 10);
        }

        /// <summary>The power of ten of an amount's tenth significant digit, the unit TradingView's money grid has
        /// there.</summary>
        public static int TenthDigit(Dec d) =>
            d.E + BigInteger.Abs(d.M).ToString(CultureInfo.InvariantCulture).Length - 10;

        /// <summary>The largest multiple of 10^<paramref name="unit"/> not above the value.</summary>
        public static Dec Floor(Dec d, int unit)
        {
            if (d.E >= unit)
                return d;
            var p = BigInteger.Pow(10, unit - d.E);
            var q = BigInteger.DivRem(d.M, p, out var rest);
            return new Dec(rest.Sign < 0 ? q - 1 : q, unit);
        }

        /// <summary>The quotient of two amounts taken on their shortest decimals (28 digits), as a double.</summary>
        public static double Quotient(double a, double b) => DivideSignificant(Dec.Of(a), Dec.Of(b), 28).ToDouble();

        /// <summary>A quantity as its exact shortest decimal (PyneCore sums an order's leg quantities as Decimals of their
        /// reprs).</summary>
        public static Dec Exact(double x) => Dec.Of(x);

        /// <summary>The decimal rounded to the number of significant digits, ties away from zero or to the even
        /// digit.</summary>
        private static Dec RoundSignificant(Dec d, int digits, bool halfEven)
        {
            var magnitude = BigInteger.Abs(d.M);
            int n = magnitude.IsZero ? 1 : magnitude.ToString(CultureInfo.InvariantCulture).Length;
            if (n <= digits)
                return d;
            int drop = n - digits;
            var p = BigInteger.Pow(10, drop);
            var q = BigInteger.DivRem(magnitude, p, out var r);
            int c = (r * 2).CompareTo(p);
            if (c > 0 || c == 0 && (!halfEven || !q.IsEven))
                q += 1;
            return new Dec(d.M.Sign < 0 ? -q : q, d.E + drop);
        }

        /// <summary>The exact quotient rounded half up (away from zero) to the number of significant digits.</summary>
        private static Dec DivideSignificant(Dec numerator, Dec denominator, int digits)
        {
            var num = BigInteger.Abs(numerator.M);
            var den = BigInteger.Abs(denominator.M);
            int sign = numerator.M.Sign * denominator.M.Sign;
            if (num.IsZero)
                return new Dec(0, 0);
            int dn = num.ToString(CultureInfo.InvariantCulture).Length, dd = den.ToString(CultureInfo.InvariantCulture).Length;
            // Scale the numerator so the integer quotient has at least digits + 2 digits.
            int k = Math.Max(0, dd + digits + 2 - dn);
            var q = BigInteger.DivRem(num * BigInteger.Pow(10, k), den, out _);
            int n = q.ToString(CultureInfo.InvariantCulture).Length;
            int drop = n - digits;
            var p = BigInteger.Pow(10, drop);
            var kept = BigInteger.DivRem(q, p, out var rest);
            // Half up: a remainder of at least half the dropped place rounds away from zero (a further fraction below
            // the integer quotient cannot lift a remainder under half to half, p being even).
            if ((rest * 2).CompareTo(p) >= 0)
                kept += 1;
            return new Dec(sign < 0 ? -kept : kept, numerator.E - denominator.E - k + drop);
        }
    }
}
