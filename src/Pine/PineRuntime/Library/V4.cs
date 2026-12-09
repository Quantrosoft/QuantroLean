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

using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    // The v4 built-ins whose v4 meaning differs from every v5 function. Only the LegacyUpgrader of the compiler calls
    // them, when it rewrites a v1 to v4 script into v5. Evidence: TradingView's migration guide "To Pine Script
    // version 5".
    public static partial class P
    {
        /// <summary>v4 iff(condition, then, _else): unlike the lazy ternary, both values are evaluated on every bar
        /// (they are arguments here), so the calls inside both keep their history (migration guide to v5: "iff() ...
        /// evaluated both the true and false expressions").</summary>
        public static T v4_iff<T>(bool condition, T then, T _else) => condition ? then : _else;

        /// <summary>v4 rsi(x, y) with an int y is ta.rsi(x, y) (migration guide to v5), with y stateful (see
        /// <see cref="V4First"/>).</summary>
        public static double v4_rsi(PineContext C, CallState cs, double x, double y)
        {
            var (inner, length) = V4First(cs, y);
            return ta_rsi(C, inner, x, length);
        }

        /// <summary>v3/v4 rma(source, length): ta.rma with a stateful length (see <see cref="V4First"/>).</summary>
        public static double v4_rma(PineContext C, CallState cs, double source, double length)
        {
            var (inner, n) = V4First(cs, length);
            return ta_rma(C, inner, source, n);
        }

        /// <summary>v3/v4 ema(source, length): ta.ema with a stateful length (see <see cref="V4First"/>).</summary>
        public static double v4_ema(PineContext C, CallState cs, double source, double length)
        {
            var (inner, n) = V4First(cs, length);
            return ta_ema(C, inner, source, n);
        }

        /// <summary>v3/v4 valuewhen(condition, source, occurrence): ta.valuewhen with a stateful occurrence (see
        /// <see cref="V4First"/>).</summary>
        public static T v4_valuewhen<T>(PineContext C, CallState cs, bool condition, T source, double occurrence)
        {
            var (inner, k) = V4First(cs, occurrence);
            return ta_valuewhen(C, inner, condition, source, k);
        }

        private sealed class FirstValue
        {
            public bool Set;
            public double Value;
            public readonly CallState Inner = CallState.Inner();
        }

        /// <summary>
        /// The value a call site got on its first call, kept for good, and the call site's state for the built-in it
        /// wraps. v4 User Manual, "Expressions, declarations and statements" (read 09.12.2026), on `sum := sum +
        /// rma(close, i)` in a for loop: "It will contain rma(close, 1) + rma(close, 1) because once rma is initialized
        /// with length 1, this length is stored until the script is removed from chart", and the list: "rma(source,
        /// length): length is stateful. ema(source, length): length is stateful. valuewhen(condition, source,
        /// occurrence): occurrence is stateful. rsi(x, y): when y is of type integer and behaves like a length, y is
        /// stateful."
        /// </summary>
        private static (CallState Inner, double Value) V4First(CallState cs, double value)
        {
            var s = cs.Get<FirstValue>();
            if (!s.Set)
            {
                s.Value = value;
                s.Set = true;
            }
            return (s.Inner, s.Value);
        }

        /// <summary>v4 rsi(x, y) with a float or series y: 100 - 100 / (1 + x / y) (migration guide to v5, the
        /// replacement it gives for that overload). The emitter calls this one when the second argument binds as
        /// a float.</summary>
        public static double v4_rsi_ratio(double x, double y) => 100.0 - 100.0 / (1.0 + x / y);

        /// <summary>v4 time() / time_close() session: a string without days used the days "23456" (Monday to Friday)
        /// in v4, all days in v5 (migration guide to v5). Strings that name their days and strings that do not start
        /// with a time range ("24x7", a named session) pass unchanged.</summary>
        public static string? v4_session(string? session)
        {
            if (session is null || session.Contains(':') || session.Length == 0 || !char.IsDigit(session.TrimStart().FirstOrDefault())
                || session.Trim() == "24x7")
                return session;
            return session + ":23456";
        }

        /// <summary>v4 gaps of the request functions: the barmerge constants were bools in v4, gaps_on true (migration
        /// guide to v5, "Some function parameters now require built-in arguments"); v5's constants are their names here.</summary>
        public static string v4_gaps(bool value) => value ? "gaps_on" : "gaps_off";

        /// <summary>v4 lookahead of the request functions: a bool, lookahead_on true (see v4_gaps).</summary>
        public static string v4_lookahead(bool value) => value ? "lookahead_on" : "lookahead_off";
    }
}
