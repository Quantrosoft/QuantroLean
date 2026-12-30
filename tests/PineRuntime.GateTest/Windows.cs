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
using System.Linq;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [WINDOWS] What the functions of ta.* keep between bars: the window of a call that is skipped, na values, a length that
    /// changes, the comparison (with or without a tolerance), the last digit of the sums, lengths that stop the script. The
    /// rules and the reference values are those PyneSys measured on TradingView (PyneCore t01_lib/t20_ta); the scripts are our
    /// own. A case adds a text on every bar of its range; the calls of the second list have to stop the script.
    /// </summary>
    internal static class Windows
    {
        private const string Helpers =
            "b(bool x) => x ? \"1\" : \"0\"\n"
            + "s(float x) => str.tostring(x)\n"
            // the distance to a reference in units far below its last digit: == has a tolerance in Pine
            + "e(float x, float reference, float unit) => str.format(\"{0}\", (x - reference) / unit)\n";

        private sealed record Case(int Version, string Name, int From, int To, string Body, string Text, string Expected);

        private static readonly Case[] s_cases =
        {
            // --- crosses
            new(6, "crosses on consecutive bars", 3, 6, "a = bar_index % 2 == 0 ? 1.0 : -1.0\nc = ta.cross(a, 0.0)\no = ta.crossover(a, 0.0)\nu = ta.crossunder(a, 0.0)",
                "b(c) + b(o) + b(u)", "101 110 101 110"),
            new(6, "cross() needs a side before, crossover() and crossunder() do not", 5, 7,
                "at(float x, float y, float z) => bar_index < 3 ? x : bar_index < 6 ? y : z\n"
                + "u = at(1, 1, 2)\nd = at(1, 1, 0)\nf = at(0, 1, 2)\ng = at(2, 1, 0)\nh = at(2, 1, 2)\nw = at(0, 1, 0)\n"
                + "u1 = ta.cross(u, 1.0)\nu2 = ta.crossover(u, 1.0)\nd1 = ta.cross(d, 1.0)\nd2 = ta.crossunder(d, 1.0)\nf1 = ta.cross(f, 1.0)\ng1 = ta.cross(g, 1.0)\n"
                + "h1 = ta.crossover(h, 1.0)\nh2 = ta.cross(h, 1.0)\nw1 = ta.crossunder(w, 1.0)\nw2 = ta.cross(w, 1.0)",
                "b(u1) + b(u2) + b(d1) + b(d2) + b(f1) + b(g1) + b(h1) + b(h2) + b(w1) + b(w2)", "0000000000 0101111010 0000000000"),
            new(6, "cross() has no tolerance", 2, 6,
                "q = 1e-12\nat(float x, float y, float z) => bar_index < 3 ? x : bar_index < 6 ? y : z\n"
                + "c1 = ta.cross(at(2, 1 - q, 0), 1.0)\nc2 = ta.cross(at(1, 1 + q, 0), 1.0)\nc3 = ta.cross(at(1, 1 - q, 2), 1.0)\n"
                + "c4 = ta.cross(at(2, bar_index == 4 ? 1 + q : 1 - q, 0), 1.0)\nc5 = ta.cross(at(2, 1, 0), 1.0)",
                "b(c1) + b(c2) + b(c3) + b(c4) + b(c5)", "00000 10010 00010 00010 01101"),
            new(5, "a cross with an na is na in v5 and keeps the side", 0, 7,
                "at(x, y, z) => bar_index < 3 or bar_index == 5 ? float(na) : bar_index < 5 ? y : z\n"
                + "o = ta.crossover(at(0, 0, 2), 1.0)\nu = ta.crossunder(at(0, 2, 0), 1.0)\nc = ta.cross(at(0, 0, 2), 1.0)\nt3(x) => na(x) ? \"n\" : x ? \"1\" : \"0\"",
                "t3(o) + t3(u) + t3(c)", "nnn nnn nnn 000 000 nnn 111 000"),

            // --- comparisons with and without the tolerance
            new(6, "steps below and above the tolerance", 12, 17,
                "r = bar_index % 2 == 0 ? 100.0 : 100.0 + 1e-12\nrc = bar_index % 2 == 0 ? 100.0 : 100.0 + 1e-8\nu = bar_index % 3 == 1 ? 100.0 + 1e-12 : 100.0\nuc = bar_index % 3 == 1 ? 100.0 + 1e-8 : 100.0\n"
                + "r1 = ta.rising(r, 1)\nr2 = ta.rising(rc, 1)\nf1 = ta.falling(r, 1)\nf2 = ta.falling(rc, 1)\np1 = ta.percentrank(u, 5)\np2 = ta.percentrank(uc, 5)\n"
                + "c = ta.cmo(r, 4)\nm = ta.mfi(r, 4)\nh = (ta.highest(u, 3) - 100.0) * 1e12\nhb = ta.highestbars(u, 3)\nx = ta.crossover(u, 100.0)",
                "b(r1) + b(r2) + b(f1) + b(f2) + str.format(\"/{0}/{1}/{2}/{3}/{4}/{5}/\", p1, p2, c, m, h, hb) + b(x)",
                "0001/100/60/NaN/100/0.995/-2/0 0100/100/100/NaN/100/0.995/0/1 0001/100/60/NaN/100/0.995/-1/0 "
                + "0100/100/60/NaN/100/0.995/-2/0 0001/100/100/NaN/100/0.995/0/1 0100/100/60/NaN/100/0.995/-1/0"),
            new(6, "percentiles between the ranks, change() without rounding", 8, 8,
                "c = 100.0 + bar_index % 4\nl(simple float p) => ta.percentile_linear_interpolation(c, 4, p) - 100\nn(simple float p) => ta.percentile_nearest_rank(c, 4, p) - 100\n"
                + "l1 = l(0)\nl2 = l(12.5)\nl3 = l(25)\nl4 = l(37.5)\nl5 = l(50)\nl6 = l(100)\nn1 = n(0)\nn2 = n(25)\nn3 = n(26)\nn4 = n(50)\nn5 = n(51)\nn6 = n(100)\n"
                + "c1 = ta.change(bar_index % 2 == 0 ? 0.001 : 0.001 + 1e-15) * 1e15\nc2 = ta.change(bar_index % 2 == 0 ? 100.0 : 100.0 + 1e-12) * 1e12",
                "str.format(\"{0}/{1}/{2}/{3}/{4}/{5}\", l1, l2, l3, l4, l5, l6) + str.format(\"|{0}/{1}/{2}/{3}/{4}/{5}\", n1, n2, n3, n4, n5, n6) + str.format(\"|{0}/{1}\", c1, c2)",
                "0/0/0.5/1/1.5/3|0/0/1/1/2/3|-1/-0.995"),

            // --- the last digits
            new(6, "variance(), stdev() and dev()", 8, 8,
                "c = 100.0 + bar_index % 4\nv = ta.variance(c, 4)\nvu = ta.variance(c, 4, false)\nd = ta.stdev(c, 4)\ndu = ta.stdev(c, 4, false)\nm = ta.dev(c, 4)\n"
                + "x = 100000000.0 + (bar_index % 2) * 0.001\nvx = ta.variance(x, 4)\ndx = ta.stdev(x, 4)",
                "str.format(\"{0}/{1}/{2}/{3}/{4}/{5}/{6}\", v, (vu * 3.0 - 5.0) * 1e16, (d * d - 1.25) * 1e16, (du * du * 3.0 - 5.0) * 1e16, m, vx, (dx * dx - vx) * 1e16)",
                "1.25/-18,189.894/2.22/-18,181.012/1/2/4.441"),
            new(6, "correlation()", 8, 9,
                "x = 100.0 + bar_index % 4\ny = 1.0 * bar_index\nlo = 0.000005 * (bar_index % 4)\nhi = 0.00001 * (bar_index % 4)\ng = bar_index % 3 == 0 ? na : x\n"
                + "k1 = ta.correlation(x, y, 4)\nk2 = ta.correlation(x, 100.0 + 0.0 * bar_index, 4)\nk3 = ta.correlation(x, y, 1)\nk4 = ta.correlation(lo, lo * 2.0, 4)\n"
                + "k5 = ta.correlation(hi, hi * 2.0, 4)\nk6 = ta.correlation(g, y, 4)",
                "e(k1, bar_index == 8 ? -0.2 : -0.6, 1e-17) + str.format(\"/{0}/{1}/{2}/{3}/\", k2, k3, k4, k5) + e(k6, bar_index == 8 ? -36.51483716701107 : -110.27480824437345, 1e-14)",
                "0/0/0/0/1/0 0/0/0/0/1/0"),
            new(6, "ema() and rma()", 10, 11,
                "x = 100.0 + (bar_index % 7) / 3.0\ng = bar_index % 3 == 0 ? na : x\ny = bar_index % 2 == 0 ? x * 1e6 : x\nz = bar_index % 2 == 0 ? 1e20 : 1.0\n"
                + "k1 = ta.ema(x, 3)\nk2 = ta.ema(x, 5)\nk3 = ta.rma(x, 3)\nk4 = ta.rma(x, 5)\nk5 = ta.ema(g, 4)\nk6 = ta.rma(g, 4)\nk7 = ta.ema(x, 1)\nk8 = ta.ema(y, 1)\nk9 = ta.ema(z, 1)\nk10 = ta.rma(y, 1)\n"
                + "at(float p, float q) => bar_index == 10 ? p : q",
                "e(k1, at(100.8125, 101.07291666666666), 1e-15) + e(k2, at(100.79423868312757, 100.97393689986282), 1e-15) + e(k3, at(100.80724483056444, 100.98260766482075), 1e-15)"
                + " + e(k4, at(100.79716266666667, 100.9043968), 1e-15) + e(k5, at(100.696, 100.95093333333332), 1e-15) + e(k6, at(100.734375, 100.88411458333333), 1e-15)"
                + " + e(k7, at(101.0, 101.33333333333333), 1e-15) + e(k8, at(101000000.0, 101.33333332836628), 1e-15) + e(k9, at(1e20, 0.0), 1e-15) + e(k10, at(101000000.0, 101.33333333333333), 1e-15)",
                "0000000000 0000000000"),
            new(6, "wma() and hma()", 10, 11,
                "x = 100.0 + (bar_index % 7) / 3.0\ng = bar_index % 3 == 0 ? na : x\nk1 = ta.wma(x, 3)\nk2 = ta.wma(x, 5)\nk3 = ta.wma(g, 4)\nk4 = ta.wma(x, 1)\nk5 = ta.hma(x, 4)\n"
                + "at(float p, float q) => bar_index == 10 ? p : q",
                "e(k1, at(100.77777777777779, 101.11111111111113), 1e-15) + e(k2, at(100.71111111111112, 100.88888888888889), 1e-15) + e(k3, at(100.56666666666666, 100.93333333333332), 1e-15)"
                + " + e(k4, at(101.0, 101.33333333333333), 1e-15) + e(k5, at(100.92222222222223, 101.33333333333333), 1e-15)",
                "00000 00000"),
            new(6, "a sum of wma() that cancels becomes 0", 1, 2,
                "k1 = ta.wma(bar_index % 2 == 0 ? 1.0 + 1.99e-10 : -0.5, 2)\nk2 = ta.wma(bar_index % 2 == 0 ? 1.0 + 2.01e-10 : -0.5, 2)\n"
                + "k3 = ta.wma(bar_index % 3 == 0 ? 1000.0 : bar_index % 3 == 1 ? (-1000.0 + 1e-3) / 2 : (-1e-3 + 5e-10) / 3, 3)\nk4 = ta.wma(bar_index % 2 == 1 ? 1.11956 - 1.11966 : 1.11961 - 1.11956, 2)\n"
                + "k5 = ta.wma(5e-11, 2)\nk6 = ta.wma(1e-10, 2)\nk7 = ta.wma(3e-10, 2)",
                "bar_index == 1 ? e(k1, 0, 1e-27) + e(k2, 6.700003514955218e-11, 1e-27) + e(k5, 0, 1e-27) + e(k6, 6.666666666666667e-11, 1e-27) + e(k7, 3e-10, 1e-27) : e(k3, 8.332939217843328e-11, 1e-27) + e(k4, 0, 1e-27)",
                "00000 00"),
            new(6, "a length of 1 is computed as any other", 3, 4,
                "float z = bar_index % 2 == 0 ? 5.0 : close * 0.0 * -1.0\nfloat n = bar_index % 3 == 0 ? na : close * 1000.0\nr = ta.rma(z, 1)\nm = ta.median(z, 1)\nk = ta.median(n, 1)\nd1 = ta.dev(n, 1)\nd2 = ta.dev(close, 1)\n"
                + "l = ta.linreg(close, 1, 0)\nw = ta.wpr(1)",
                "b(1.0 / r < 0) + b(1.0 / m < 0) + b(k == close * 1000.0) + b(na(d1)) + s(d2) + b(na(l)) + b(w == 100 * (close - high) / (high - low))",
                "0101011 0010011"),

            // --- na in the arguments
            new(6, "an na percentage is 0 for the nearest rank and na between the ranks", 3, 6,
                "float p = na\nx = float(bar_index * 7 % 5)\nr = ta.percentile_nearest_rank(x, 5, p)\nl = ta.percentile_linear_interpolation(x, 5, p)", "s(r) + s(l)", "NaNNaN 0NaN 0NaN 0NaN"),
            new(6, "an na length gives na in four functions", 6, 7,
                "int n = na\nr = ta.percentile_nearest_rank(close, n, 75)\nl = ta.percentile_linear_interpolation(close, n, 75)\nm = ta.median(close, n)\nk = ta.mode(close, n)", "b(na(r) and na(l) and na(m) and na(k))", "1 1"),
            new(6, "na values have a rank in a percentile and no place in median() and mode()", 4, 7,
                "float x = bar_index < 3 ? na : bar_index\nl1 = ta.percentile_linear_interpolation(x, 5, 0)\nl2 = ta.percentile_linear_interpolation(x, 5, 50)\nl3 = ta.percentile_linear_interpolation(x, 5, 75)\n"
                + "l4 = ta.percentile_linear_interpolation(x, 5, 100)\nn1 = ta.percentile_nearest_rank(x, 5, 20)\nn2 = ta.percentile_nearest_rank(x, 5, 60)\nn3 = ta.percentile_nearest_rank(x, 5, 80)\nm = ta.median(x, 5)\nk = ta.mode(x, 5)",
                "str.format(\"{0}/{1}/{2}/{3}|{4}/{5}\", l1, l2, l3, l4, n1, n2) + str.format(\"/{0}|{1}/{2}\", n3, m, k)",
                "NaN/NaN/3.25/4|NaN/NaN/3|NaN/NaN NaN/3/4.25/5|NaN/3/4|NaN/NaN NaN/4/5.25/6|NaN/4/5|NaN/NaN 3/5/6.25/7|3/5/6|5/3"),
            new(6, "an na bar of a full window", 7, 7,
                "float x = bar_index % 7 == 0 ? na : bar_index % 13\nl1 = ta.percentile_linear_interpolation(x, 5, 0)\nl2 = ta.percentile_linear_interpolation(x, 5, 50)\nm = ta.median(x, 5)\nk = ta.mode(x, 5)",
                "str.format(\"{0}/{1}/{2}/{3}\", l1, l2, m, k)", "3/5/4/2"),
            new(6, "mode() with holes", 5, 9, "int x = bar_index % 2 == 0 ? na : 1\nm = ta.mode(x, 4)", "s(m)", "NaN NaN 1 1 1"),
            new(6, "valuewhen() of an na", 3, 9,
                "on = bar_index % 3 == 0\nfloat x = bar_index % 2 == 0 ? na : bar_index\nv0 = ta.valuewhen(on, x, 0)\nv1 = ta.valuewhen(on, x, 1)\nv2 = ta.valuewhen(on, x, 2)", "str.format(\"{0}/{1}/{2}\", v0, v1, v2)",
                "3/NaN/NaN 3/NaN/NaN 3/NaN/NaN NaN/3/NaN NaN/3/NaN NaN/3/NaN 9/NaN/3"),

            // --- calls that are skipped, lengths that change
            new(6, "the window of a skipped call holds the values of its last calls", 14, 18,
                "x = bar_index < 6 ? 100.0 - bar_index : 200.0 + bar_index\nfloat y = na\nif bar_index < 6 or bar_index > 13\n    y := ta.lowest(x, 4)", "s(y)", "95 95 95 214 215"),
            new(6, "a length that grows again reads its whole window", 9, 16,
                "x = bar_index == 5 ? 10.0 : 100.0 + bar_index\ny = bar_index == 5 ? 900.0 : 200.0 - bar_index\nn = bar_index == 10 or bar_index == 11 ? 3 : 10\nl = ta.lowest(x, n)\nh = ta.highest(y, n)", "s(l) + \"/\" + s(h)",
                "10/900 108/192 109/191 10/900 10/900 10/900 106/194 107/193"),
            new(6, "a skipped tr() and atr()", 0, 6,
                "t0 = ta.tr(true)\nfloat t1 = na\nfloat a1 = na\nif bar_index % 2 == 0\n    t1 := ta.tr(true)\n    a1 := ta.atr(3)", "bar_index % 2 == 1 ? \"-\" : b(t0 == t1) + b(na(a1))", "11 - 11 - 10 - 10"),
            new(6, "a skipped sar() is na", 0, 5,
                "x = ta.sar(0.02, 0.02, 0.2)\nfloat y = 0\nif bar_index % 2 == 0\n    y := ta.sar(0.02, 0.02, 0.2)", "b(na(x)) + b(na(y))", "11 00 01 00 01 00"),
            new(6, "a variable of ta is one series, accdist and vwap one per call of a function", 10, 14,
                "f() => [ta.nvi, ta.obv, ta.pvi, ta.pvt, ta.wad]\ng() => [ta.accdist, ta.vwap]\nv1 = ta.nvi\nv2 = ta.obv\nv3 = ta.pvi\nv4 = ta.pvt\nv5 = ta.wad\nv6 = ta.accdist\nv7 = ta.vwap\nstring r = \"-\"\nif bar_index % 2 == 0\n"
                + "    [w1, w2, w3, w4, w5] = f()\n    [w6, w7] = g()\n    r := b(ta.nvi == v1 and ta.obv == v2 and ta.pvi == v3 and ta.pvt == v4 and ta.wad == v5 and ta.accdist == v6 and ta.vwap == v7)"
                + " + b(w1 == v1 and w2 == v2 and w3 == v3 and w4 == v4 and w5 == v5) + b(w6 == v6) + b(w7 == v7)",
                "r", "1100 - 1100 - 1100"),
            new(6, "change() of a bool before its history", 0, 7,
                "on = bar_index % 4 < 2\nc1 = ta.change(on)\nc2 = ta.change(on, 2)", "b(c1) + b(c2)", "00 00 11 01 11 01 11 01"),
            new(5, "change() of a bool before its history is na in v5", 0, 7,
                "on = bar_index % 4 < 2\nc1 = ta.change(on)\nc2 = ta.change(on, 2)\nt3(x) => na(x) ? \"n\" : x ? \"1\" : \"0\"", "t3(c1) + t3(c2)", "nn 0n 11 01 11 01 11 01"),
            new(6, "vwap() starts on the first bar and on the first bar there is of a day", 0, 23, "v = ta.vwap(hlc3)\nw = ta.vwap", "b(v == hlc3) + b(v == w)",
                "11 01 01 01 01 11 01 01 01 11 01 01 01 01 01 11 01 01 01 01 01 11 01 01"),

            // --- a quotient of two ints as a length
            new(5, "int / int is an int with a fraction (v5)", 9, 10, Quotients, "r", "1111111111 1111111111"),
            new(6, "int / int is an int with a fraction (v6)", 9, 10, Quotients, "r", "1111111111 1111111111"),
        };

        private const string Quotients =
            "R = input.int(14)\nv1 = ta.highest(R / 8)\nv2 = ta.sma(close, R / 8)\nv3 = close[R / 8]\nv4 = ta.median(close, R / 4)\nw4 = ta.median(close, 3)\nv5 = ta.mode(close, R / 4)\nw5 = ta.mode(close, 3)\n"
            + "v6 = ta.percentile_nearest_rank(close, R / 4, 100)\nw6 = ta.percentile_nearest_rank(close, 3, 100)\nv7 = ta.percentile_linear_interpolation(close, R / 4, 50)\nv8 = ta.valuewhen(close > 0, close, R / 8)\n"
            + "v9 = ta.cog(close, R / 4)\nw9 = ta.cog(close, 3)\n"
            + "r = b(R / 8 == 1.75) + b(v1 == high) + b(v2 == close) + b(v3 == close[1]) + b(v4 == w4) + b(v5 == w5) + b(v6 == w6) + b(v7 == w4) + b(v8 == close[1]) + b(v9 == w9)";

        // Calls with a length that is not positive: the script stops on its first bar.
        private static readonly string[] s_stops =
        {
            "ta.alma(close, 0, 0.85, 6)", "ta.atr(0)", "ta.bbw(close, 0, 2)", "ta.cci(close, 0)", "ta.change(close, 0)", "ta.cmo(close, 0)", "ta.cog(close, 0)", "ta.correlation(close, open, 0)",
            "ta.dev(close, 0)", "ta.ema(close, 0)", "ta.falling(close, 0)", "ta.highest(close, 0)", "ta.highest(0)", "ta.highestbars(close, 0)", "ta.highestbars(0)", "ta.hma(close, 0)", "ta.kcw(close, 0, 1.5)",
            "ta.linreg(close, 0, 0)", "ta.lowest(close, 0)", "ta.lowest(0)", "ta.lowestbars(close, 0)", "ta.lowestbars(0)", "ta.median(close, 0)", "ta.mfi(hlc3, 0)", "ta.mode(close, 0)", "ta.mom(close, 0)",
            "ta.percentile_linear_interpolation(close, 0, 50)", "ta.percentile_nearest_rank(close, 0, 50)", "ta.percentrank(close, 0)", "ta.range(close, 0)", "ta.rci(close, 0)", "ta.rising(close, 0)", "ta.rma(close, 0)",
            "ta.roc(close, 0)", "ta.rsi(close, 0)", "ta.sma(close, 0)", "ta.stdev(close, 0)", "ta.stoch(close, high, low, 0)", "ta.tsi(close, 0, 25)", "ta.tsi(close, 13, 0)", "ta.variance(close, 0)",
            "ta.vwma(close, 0)", "ta.wma(close, 0)", "ta.wpr(0)", "ta.lowest(close, bar_index % 2 == 0 ? 0 : 3)", "ta.highest(close, bar_index % 2 == 0 ? 0 : 3)", "ta.sma(close, bar_index % 2 == 0 ? 0 : 3)",
            "ta.lowest(close, -1)", "ta.median(close, input.int(4) / 8)", "ta.mode(close, input.int(4) / 8)", "ta.percentile_nearest_rank(close, input.int(4) / 8, 100)",
            "ta.percentile_linear_interpolation(close, input.int(4) / 8, 50)", "[x, y, z] = ta.bb(close, 0, 2)", "[x, y, z] = ta.dmi(0, 14)", "[x, y, z] = ta.dmi(14, 0)", "[x, y, z] = ta.kc(close, 0, 1.5)",
            "[x, y, z] = ta.macd(close, 0, 26, 9)", "[x, y, z] = ta.macd(close, 12, 0, 9)", "[x, y, z] = ta.macd(close, 12, 26, 0)", "[x, y] = ta.supertrend(3, 0)",
        };

        public static void Run(Action<string, bool> check)
        {
            // Bars of four hours from 04:00 on; the second day starts at 08:00.
            var bars = PineBars.Create(24);
            long day = (long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0, slot = 1; i < 24; i++, slot += slot == 5 ? 3 : 1)
            {
                double close = 100 + i * 7 % 11;
                bars.Add(day + slot * 4 * 3600000L, i, close, close + 1 + i % 3, close - 2 - i % 4, close + 0.5, 10 + i * 5 % 7);
            }
            foreach (var c in s_cases)
            {
                string got = Execute(c.Version, $"{Helpers}{c.Body}\nvar string text = \"\"\nif bar_index >= {c.From} and bar_index <= {c.To}\n    string add = {c.Text}\n    text := text + add + \" \"\nif barstate.islast\n    log.info(\"{{0}}\", text)\n", bars);
                bool ok = got == c.Expected;
                check($"windows: {c.Name}" + (ok ? "" : $": got {got}, expected {c.Expected}"), ok);
            }
            foreach (string call in s_stops)
            {
                string got = Execute(6, (call[0] == '[' ? "" : "x = ") + call + "\nif barstate.islast\n    log.info(\"runs\")\n", bars);
                bool ok = got.StartsWith("stops: Error on bar 0", StringComparison.Ordinal);
                check($"windows: {call} stops" + (ok ? "" : ", got " + got), ok);
            }
        }

        // The text a script logs on its last bar.
        private static string Execute(int version, string script, PineBars bars)
        {
            var compiled = PineScriptCompiler.Compile($"//@version={version}\nindicator(\"windows\")\n{script}", "windows.pine");
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(3));
            try
            {
                var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
                var c = PineRunner.Run(compiled.Factory!, bars, symbol, PineTimeframe.Parse("240"), compiled.Version);
                string log = c.Out.Logs.Count > 0 ? c.Out.Logs[0] : "] [info] nothing";
                return log.Substring(log.IndexOf("] [info] ", StringComparison.Ordinal) + 9).TrimEnd();
            }
            catch (Exception e)
            {
                return "stops: " + e.Message;
            }
        }
    }
}
