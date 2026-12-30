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
using System.Text;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [VALUES] Results of single calls on strings, arrays, slices and matrices at the edges of their arguments: na, out of
    /// range, empty, duplicates. The rules are those PyneSys measured on TradingView (PyneCore t01_lib/t05_string,
    /// t06_array, t08_matrix); the scripts are our own. A case is the body of a function whose last line is the text the
    /// function gives; the cases of the second list have to stop the script.
    /// </summary>
    internal static class Values
    {
        private const string A = "a = array.from(10, 20, 30, 40)\n";
        private const string G = "z = bar_index * 0\na33 = color.new(color.rgb(200, 10, 40), 33)\nb77 = color.new(color.rgb(20, 90, 250), 77)\nstring s = \"\"\n";

        private static readonly (string Body, string Expected)[] s_values =
        {
            // the pattern of str.format(): quotes, braces, missing arguments, styles
            ("str.format(\"'{'0'}' '{0}'{0}'{0}' it''s '{'''}'\", 1)", "{0} {0}1{0} it's {'}"),
            ("str.format(\"{0} 'open {0}\", 1)", "1 open {0}"),
            ("str.format(\"x'\", 1)", "x"),
            ("str.format(\"{0}|{1}|a}\", \"a'b\")", "a'b|{1}|a}"),
            ("str.format(\"'{'\\\"p\\\": {0,number,#.##}, '\\\"{{t}}\\\"}'\", 1.234)", "{\"p\": 1.23, \"{{t}}\"}"),
            ("str.format(\"{0,NUMBER,#.#}|{0, number, integer}|{0, number, #.#}|{0,number,#.# }|{0,number,'#'.##}\", 1.234)", "1.2|1| 1.2|1.2 |#1.23"),
            ("str.format(\"{0, number, currency}|{1, number, percent}\", 1340000, 0.1)", "$1,340,000.00|10%"),
            ("str.format(\"{0} {1} {2} {3}\", 1, 2.5, true, \"s\")", "1 2.5 true s"),
            ("str.format(\"{0} {1} {2} {3}\", array.from(1.5, 2.5), array.from(\"a\", \"b\"), array.new<float>(0), array.new<float>(1))", "[1.5, 2.5] [a, b] [] [NaN]"),

            // positions in a string
            ("str.format(\"{0}|{1}|{2}|{3}\", str.substring(\"hello\", na), str.substring(\"hello\", 3, na), str.substring(\"hello\", na, na), str.repeat(\"a\", na))", "hello|lo|hello|"),
            ("str.replace(\"aXbXcXd\", \"X\", \"-\", 1) + \" \" + str.replace(\"aXbXcXd\", \"X\", \"-\", 3) + \" \" + str.replace(\"aXb\", \"X\", \"-\", na)", "aXb-cXd aXbXcXd a-b"),
            ("str.replace(\"aaaa\", \"aa\", \"-\", 0) + \" \" + str.replace(\"aaaa\", \"aa\", \"-\", 1) + \" \" + str.replace(\"aaaa\", \"aa\", \"-\", 2) + \" \" + str.replace(\"aaaa\", \"aa\", \"-\", 3)", "-aa a-a aa- aaaa"),
            ("str.replace(\"abc\", \"\", \"-\", 0) + \" \" + str.replace(\"abc\", \"\", \"-\", 2) + \" \" + str.replace(\"abc\", \"\", \"-\", 3) + \" \" + str.replace(\"abc\", \"\", \"-\", 4)", "-abc ab-c abc- abc-"),

            // the na string is ""
            ("string s = na\nstr.format(\"{0}|{1}|{2}|{3}|{4}\", s, \"x\" + s + \"y\", str.length(s), na(\"\"), s == \"\")", "|xy|0|true|true"),
            ("string s = na\na = array.from(\"b\", \"a\", s)\narray.sort(a)\narray.join(a, \",\") + \"|\" + array.join(array.from(\"a\", \"b\"), s)", ",a,b|ab"),
            ("string s = na\nm = map.new<string, int>()\nm.put(s, 5)\nstr.format(\"{0} {1} {2} {3}\", m.get(\"\"), m.contains(s), m.remove(s), m.size())", "5 true 5 0"),
            ("string s = na\na = array.from(\"a\", s)\nb = array.from(\"b\", s, \"a\")\narray.sort(b, order.descending)\nstr.tostring(a) + str.format(\"{0}{1}{2}\", a, b, array.sort_indices(array.from(\"b\", \"a\", s)))", "[a, ][a, ][b, a, ][2, 1, 0]"),
            ("string s = na\nstr.replace(\"abc\", s, \"-\")", "-abc"),

            // indexes of an array
            (A + "str.format(\"{0} {1} {2}\", array.get(a, -1), array.get(a, -4), array.remove(a, -1))", "40 10 40"),
            (A + "array.insert(a, 4, 77)\narray.insert(a, -1, 66)\narray.insert(a, -6, 55)\nstr.tostring(a)", "[55, 10, 20, 30, 40, 66, 77]"),
            (A + "array.fill(a, 5, 3, 1)\nstr.tostring(a)", "[10, 20, 30, 40]"),
            (A + "array.fill(a, 5, na, 2)\narray.fill(a, 6, 3, na)\nstr.tostring(a)", "[5, 5, 30, 6]"),
            (A + "str.format(\"{0} {1} {2}\", array.percentrank(a, na), array.max(a, na), array.min(a, na))", "0 40 10"),
            ("a = array.new<int>()\narray.set(a, na, 1)\nx = array.remove(a, na)\ny = array.get(a, na)\narray.insert(a, na, 7)\nstr.format(\"{0} {1} {2}\", x, y, a)", "NaN NaN [7]"),
            ("a = array.new<bool>()\nstr.format(\"{0} {1} {2}\", array.every(a), array.some(a), array.includes(a, true))", "false false false"),

            // order and search
            ("a = array.from(30.0, 20.0, 10.0, na)\nb = array.copy(a)\narray.sort(a)\narray.sort(b, order.descending)\nstr.format(\"{0} {1}\", a, b)", "[10.0, 20.0, 30.0, NaN] [NaN, 30.0, 20.0, 10.0]"),
            ("str.format(\"{0} {1} {2}\", array.sort_indices(array.from(30.0, 20.0, 10.0, na)), array.sort_indices(array.from(30.0, 20.0, 10.0, na), order.descending), array.sort_indices(array.from(na, na, 5.0, 1.0)))", "[2, 1, 0, 3] [3, 0, 1, 2] [3, 2, 0, 1]"),
            ("a = array.from(10, 20, 20, 20, 30, 40)\ns = \"\"\nfor v in array.from(5, 10, 15, 20, 25, 30, 40, 45)\n    s += str.format(\"{0},{1},{2} \", array.binary_search(a, v), array.binary_search_leftmost(a, v), array.binary_search_rightmost(a, v))\ns",
                "-1,0,0 0,0,0 -1,0,1 2,1,3 -1,3,4 4,4,4 5,5,5 -1,5,6 "),
            ("a = array.from(100.0, 101.0, 100.0, 102.0)\nstr.format(\"{0} {1} {2} {3} {4}\", array.indexof(a, 100.000000000001), array.lastindexof(a, 100.000000000001), array.lastindexof(a, 100.00000001), array.includes(a, 100.000000000001), array.binary_search(array.from(100.0, 101.0, 102.0), 100.000000000001))", "0 2 -1 true -1"),

            // statistics with na among the elements
            ("a = array.from(1.0, na, 3.0, 5.0)\nstr.format(\"{0} {1} {2} {3} {4} {5}\", array.avg(a), array.sum(a), array.min(a), array.max(a), array.range(a), array.median(a))", "3 9 1 5 4 3"),
            ("a = array.from(1.0, na, 3.0, 5.0)\nstr.tostring(array.variance(a)) + \" \" + str.tostring(array.variance(a, false)) + \" \" + str.tostring(array.stdev(a)) + \" \" + str.tostring(array.stdev(a, false))", "2.6666666667 4 1.6329931619 2"),
            ("a = array.new<float>(3)\nstr.format(\"{0} {1} {2}\", array.avg(a), array.sum(a), array.min(a))", "NaN NaN NaN"),
            ("a = array.standardize(array.from(1.0, 2.0, 3.0, na))\nstr.format(\"{0} {1} {2} {3}\", array.get(a, 0) == -1.2247448713915887, array.get(a, 1), array.get(a, 2) == 1.2247448713915887, array.get(a, 3))", "true 0 true NaN"),
            ("str.format(\"{0} {1} {2}\", array.standardize(array.from(5.0, 5.0)), array.standardize(array.new<float>(2)), array.standardize(array.new<float>(0)))", "[1.0, 1.0] [NaN, NaN] []"),
            ("a = array.standardize(array.from(1, 2, 6, 7, 8, 9, 10, 11))\nstr.tostring(array.get(a, 0) == -1.7002089231955175 and array.get(a, 7) == 1.2566761606227739)", "true"),
            ("str.tostring(array.percentrank(array.from(7.0), 0))", "NaN"),

            // percentiles with na among the elements: they count and stand at the end
            ("a = array.from(10.0, na, 20.0, 30.0, na, 40.0)\ns = \"\"\nfor p in array.from(0, 25, 50, 60, 75, 100)\n    s += str.format(\"{0} \", array.percentile_nearest_rank(a, p))\ns", "10 20 30 40 NaN NaN "),
            ("a = array.from(10.0, na, 20.0, 30.0, na, 40.0)\ns = \"\"\nfor p in array.from(0, 10, 25, 50, 75, 100)\n    s += str.format(\"{0} \", array.percentile_linear_interpolation(a, p))\ns", "10 NaN 20 NaN NaN NaN "),
            ("a = array.from(10.0, na, 20.0, 30.0, na, 40.0)\ns = \"\"\nfor i in array.from(0, 1, 2, 5)\n    s += str.format(\"{0} \", array.percentrank(a, i))\ns", "0 NaN 20 60 "),
            ("a = array.new<float>(7, 1850881427649.2317)\nb = array.new<float>(3, 1850881427649.2317)\nstr.format(\"{0} {1} {2} {3} {4}\", array.variance(a), array.stdev(a), array.get(array.standardize(a), 0), array.variance(b), array.variance(b, false))", "-1,073,741,824 NaN NaN 0 -1,073,741,824"),

            // an int in a container of floats is a float
            ("n = 3\na = array.from(1, 2.0)\narray.push(a, 2)\narray.set(a, 0, n)\nb = array.from(1.5)\narray.concat(b, array.from(5, 6))\nc = array.new<float>(2, 1)\narray.fill(c, 4)\narray.insert(c, 0, 9)\narray.unshift(c, 8)\nstr.format(\"{0} {1} {2}\", a, b, c)", "[3.0, 2.0, 2.0] [1.5, 5.0, 6.0] [8.0, 9.0, 4.0, 4.0]"),
            ("k = map.new<string, float>()\nk.put(\"a\", 1)\nm = matrix.new<float>(1, 1, -3)\nx = m.row(0)\nm.set(0, 0, 5)\nm.add_row(1, array.from(8))\nstr.format(\"{0} {1} {2}\", array.from(k.get(\"a\")), x, m.col(0))", "[1.0] [-3.0] [5.0, 8.0]"),

            // a slice is a window on its array: what is written through it is written there, and its size follows its own calls
            (A + "s = array.slice(a, 0, 2)\nx = array.remove(s, 0)\nstr.format(\"{0} {1} {2}\", x, a, s)", "10 [20, 30, 40] [20]"),
            (A + "s = array.slice(a, 0, 2)\nx = array.pop(s)\nstr.format(\"{0} {1} {2}\", x, a, s)", "20 [10, 30, 40] [10]"),
            (A + "s = array.slice(a, 0, 2)\narray.clear(s)\nstr.format(\"{0} {1}\", a, array.size(s))", "[30, 40] 0"),
            (A + "s = array.slice(a, 0, 2)\narray.push(s, 99)\nstr.format(\"{0} {1}\", a, s)", "[10, 20, 99, 30, 40] [10, 20, 99]"),
            (A + "s = array.slice(a, 0, 2)\narray.remove(a, 0)\nstr.tostring(s)", "[20, 30]"),
            (A + "s = array.slice(a, 1, 3)\narray.unshift(a, 99)\nstr.tostring(s)", "[10, 20]"),
            (A + "f = array.slice(a, 0, 2)\nb = array.slice(a, 2, 4)\narray.push(f, 99)\nstr.format(\"{0} {1}\", f, b)", "[10, 20, 99] [99, 30]"),
            (A + "b = array.slice(a, 2, 4)\narray.remove(a, 0)\nn = array.size(b)\narray.push(a, 77)\nstr.format(\"{0} {1}\", n, b)", "1 [40, 77]"),
            (A + "f = array.slice(a, 0, 2)\nb = array.slice(a, 2, 4)\narray.clear(f)\nn = array.size(b)\narray.push(a, 77)\narray.push(a, 88)\nstr.format(\"{0} {1}\", n, b)", "0 [77, 88]"),
            (A + "m = array.slice(a, 0, 3)\ni = array.slice(m, 0, 2)\narray.push(i, 99)\nstr.format(\"{0} {1} {2}\", a, m, i)", "[10, 20, 99, 30, 40] [10, 20, 99, 30] [10, 20, 99]"),
            (A + "array.set(array.slice(a, 1, 3), -1, 99)\narray.fill(array.slice(a, 0, 2), 5)\nstr.tostring(a)", "[5, 5, 99, 40]"),
            ("a = array.from(40, 10, 30, 20)\narray.sort(array.slice(a, 0, 3))\nx = str.tostring(a)\narray.reverse(array.slice(a, 0, 2))\nx + \" \" + str.tostring(a)", "[10, 30, 40, 20] [30, 10, 40, 20]"),
            (A + "array.concat(array.slice(a, 0, 2), array.from(7, 8))\nstr.tostring(a)", "[10, 20, 7, 8, 30, 40]"),

            // an na index of a matrix
            ("m = matrix.new<float>(2, 2, 7)\nmatrix.set(m, na, 0, 5)\nmatrix.set(m, 0, na, 5)\nstr.format(\"{0} {1} {2} {3} {4}\", matrix.get(m, na, 0), matrix.get(m, 0, na), na(matrix.row(m, na)), na(matrix.col(m, na)), matrix.avg(m))", "NaN NaN true true 7"),

            // color.from_gradient(): the hue of a translucent end counts less, an na end not at all
            (G + "s += hex(color.from_gradient(z + 0.0, 0, 1, a33, b77)) + \", \"\ns += hex(color.from_gradient(z + 0.25, 0, 1, a33, b77)) + \", \"\ns += hex(color.from_gradient(z + 0.5, 0, 1, a33, b77)) + \", \"\ns", "199 10 40 33, 181 18 61 44, 153 30 93 55, "),
            (G + "s += hex(color.from_gradient(z + 1.0, 0, 1, a33, b77)) + \", \"\ns += hex(color.from_gradient(z + 159 / 10.0 - 15.0, 0, 100, #F23645, #4CAF50)) + \", \"\ns += hex(color.from_gradient(z + 50, 0, 100, color.new(#2962FF, 100), #FDD835)) + \", \"\ns", "20 90 250 77, 240 55 69 0, 253 216 53 50, "),
            (G + "s += hex(color.from_gradient(z + 7 / 1000, 0, 1, color(na), b77)) + \", \"\ns += hex(color.from_gradient(z + 17 / 1000, 0, 1, color(na), b77)) + \", \"\ns += hex(color.from_gradient(z + 151 / 10.0 - 15.0, 0, 100, color.new(color.rgb(77, 66, 55), 40), color(na))) + \", \"\ns", "20 89 250 100, 20 90 249 100, 76 66 54 40, "),
            (G + "s += hex(color.from_gradient(z + 100, 0, 100, #F23645, color(na))) + \", \"\ns += hex(color.from_gradient(z + 50, 100, 0, color.new(color.rgb(1, 2, 3), 90), color.rgb(254, 128, 7))) + \", \"\ns += hex(color.from_gradient(z + 50, 50, 50, #F23645, #4CAF50)) + \", \"\ns", "0 0 0 100, 1 2 3 90, 0 0 0 100, "),

            // color.rgb(): fractions dropped, constants cut to 0..255, an na channel is 0
            (G + "s += hex(color.rgb(127.6 + z, 254.7 + z, 0.5 + z)) + \", \"\ns += hex(color.rgb(127.6, 254.7, 300)) + \", \"\ns += hex(color.rgb(-20, -0.5, 255.6, 110)) + \", \"\ns", "127 254 0 0, 127 254 255 0, 0 0 255 100, "),
            (G + "s += hex(color.rgb(na, 10, 10)) + \", \"\ns += hex(color.rgb(z > 0 ? 1.0 : na, 10, 10)) + \", \"\ns += hex(color.rgb(10, 10, 10, na)) + \", \"\ns", "0 10 10 0, 0 10 10 0, 10 10 10 100, "),
            (G + "s += hex(color.rgb(10, 10, 10, z > 0 ? 1.0 : na)) + \", \"\ns", "10 10 10 100, "),
            (G + "for t in array.from(30, 50.3, 0.4, 0.7, 2.5, 110, -10)\n    s += str.format(\"{0} \", color.t(color.new(#F23645, z + t)))\ns", "30 50 0 1 2 100 0 "),

            // tables: one per position, an na column or row is the first one
            ("x = table.new(position.top_left, 1, 1)\ny = table.new(position.top_left, 1, 1)\nw = table.new(position.top_right, 1, 1)\nn = array.size(table.all)\ntable.set_position(w, position.top_left)\nstr.format(\"{0} {1}\", n, array.size(table.all))", "2 1"),
            ("int none = na\nx = table.new(position.top_left, 2, 2)\ntable.cell(x, none, none, \"na\")\ntable.cell_set_tooltip(x, none, 0, \"tip\")\ntable.merge_cells(x, none, none, none, none)\ntable.clear(x, none, none)\ny = table.new(position.top_left, none, none)\n\"ok\"", "ok"),

            // matrices: every digit as TradingView's
            ("m = matrix.new<float>()\nm.add_row(0, array.from(3.0, 3.0))\nm.add_row(1, array.from(3.0, 3.0))\np = m.pow(0)\nstr.format(\"{0} {1}\", p.row(0), p.row(1))", "[1.0, 0.0] [0.0, 1.0]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(2.5, -1.3, 0.7))\nm.add_row(1, array.from(3.1, 4.2, -2.2))\nm.add_row(2, array.from(0.6, 1.8, 5.4))\nx = m.inv()\ny = m.pinv()\nstr.format(\"{0} {1} {2}\", x.row(0), x.row(1), y.row(2))", "[0.2888744307091737, 0.08978529603122967, -8.674907829104276E-4] [-0.1958360442420299, 0.14183474300585552, 0.08317067881153761] [0.03318152244632401, -0.057254391672088484, 0.15755801344610712]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(1.0, 2.0, 3.0))\nm.add_row(1, array.from(4.0, 5.0, 6.0))\nx = m.pinv()\nstr.format(\"{0} {1}\", x.col(0), x.col(1))", "[-0.9444444444444444, -0.11111111111111116, 0.7222222222222223] [0.4444444444444444, 0.11111111111111116, -0.22222222222222232]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(0.3, -1.7))\nm.add_row(1, array.from(2.9, 0.4))\nm.add_row(2, array.from(-0.6, 1.1))\nx = m.pinv()\nstr.format(\"{0} {1}\", x.row(0), x.row(1))", "[0.033409726178017414, 0.3274206154702134, -0.06742882880495979] [-0.39898260627657756, 0.09466530660908501, 0.25805767880562225]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(2.0))\nm.add_row(1, array.from(-1.0))\nm.add_row(2, array.from(3.5))\nstr.format(\"{0}\", m.pinv().row(0))", "[0.11594202898550726, -0.057971014492753624, 0.20289855072463767]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(0.0, 0.0))\nx = m.pinv()\nstr.format(\"{0} {1}\", x.rows(), x.avg() == 0)", "2 true"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(1.0, -2.0))\nm.add_row(1, array.from(3.0, 4.0))\nv = m.eigenvectors()\nstr.format(\"{0} {1} {2}\", m.eigenvalues(), v.row(0), v.row(1))", "[2.5, 2.5] [-0.6454972243679028, -0.5] [0.0, 1.0]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(6.0, -2.0, 1.0))\nm.add_row(1, array.from(3.0, 1.0, 0.0))\nm.add_row(2, array.from(1.0, 1.0, 4.0))\nv = m.eigenvectors()\nstr.format(\"{0} {1} {2} {3}\", m.eigenvalues(), v.row(0), v.row(1), v.row(2))", "[5.690647448028615, 2.6546762759856946, 2.6546762759856946] [0.6523918785316141, -1.2032400944858939, -0.5006064382162043] [0.41725063699200093, -1.7765063000831192, 0.508200383091392] [0.6326821814748398, 1.1323781497041652, 1.1043464254892768]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(0.0, 1.0, 0.0))\nm.add_row(1, array.from(0.0, 0.0, 1.0))\nm.add_row(2, array.from(1.0, 0.0, 0.0))\nv = m.eigenvectors()\nstr.format(\"{0} {1}\", m.eigenvalues(), v.row(0))", "[-0.5000000000000002, -0.5000000000000002, 1.0000000000000002] [0.06711560552140218, 0.8137334712067351, -0.5773502691896257]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(1.0, 2.0))\nm.add_row(1, array.from(3.0, 4.0))\nv = m.eigenvectors()\nstr.format(\"{0} {1} {2}\", m.eigenvalues(), v.row(0), v.row(1))", "[-0.37228132326901425, 5.372281323269014] [-0.8245648401323937, -0.42222915041526043] [0.5657674649689923, -0.9230523142501933]"),
            ("m = matrix.new<float>()\nm.add_row(0, array.from(4.0, 1.0, 2.0))\nm.add_row(1, array.from(1.0, 3.0, 0.0))\nm.add_row(2, array.from(2.0, 0.0, 5.0))\nstr.format(\"{0} {1}\", m.eigenvalues(), m.eigenvectors().row(0))", "[6.669079088282288, 3.476023602918134, 1.854897308799577] [-0.631178968776483, 0.37436195478307144, -0.6793130619863368]"),
            ("m = matrix.new<float>(120, 120, 0)\nfor i = 0 to 119\n    m.set(i, i, math.pow(2.0, i < 60 ? 20 : -20))\nx = m.inv()\nstr.format(\"{0}\", array.from(x.get(0, 0), x.get(119, 119)))", "[9.5367431640625E-7, 1048576.0]"),
        };

        // Calls that stop the script.
        private static readonly string[] s_stops =
        {
            "str.format(\"a{\", 1)",
            "str.format(\"{{0}}\", 1)",
            "str.format(\"{0 ,number,#.#}\", 1.2)",
            A + "str.tostring(array.get(a, -5))",
            A + "str.tostring(array.get(a, 4))",
            A + "array.insert(a, 5, 1)\nstr.tostring(a)",
            A + "array.insert(a, -5, 1)\nstr.tostring(a)",
            A + "array.fill(a, 5, 0, 99)\nstr.tostring(a)",
            A + "array.fill(a, 5, na, -1)\nstr.tostring(a)",
            A + "array.fill(a, 5, -2)\nstr.tostring(a)",
            A + "array.fill(a, 5, 4, 4)\nstr.tostring(a)",
            "a = array.new<int>()\narray.fill(a, 5)\nstr.tostring(a)",
            "a = array.new<int>()\narray.insert(a, 1, 5)\nstr.tostring(a)",
            A + "str.tostring(array.percentrank(a, -1))",
            A + "str.tostring(array.percentile_nearest_rank(a, 101))",
            A + "str.tostring(array.get(array.slice(a, 1, 3), -3))",
            "m = matrix.new<float>(2, 2, 7)\nstr.tostring(matrix.get(m, 2, 0))",
            "m = matrix.new<float>(2, 2, 7)\nstr.tostring(matrix.get(m, -1, 0))",
            "int none = na\nx = table.new(position.top_left, none, none)\ntable.cell(x, 0, 0, \"\")\n\"\"",
            "int none = na\nx = table.new(position.top_left, 5, none)\ntable.cell(x, none, none, \"\")\n\"\"",
            "m = matrix.new<float>()\nm.add_row(0, array.from(1.0, 2.0))\nm.add_row(1, array.from(2.0, 4.0))\nstr.tostring(m.inv())",
            "m = matrix.new<float>()\nm.add_row(0, array.from(1.0, 1.0))\nm.add_row(1, array.from(1.0, 1.000000000001))\nstr.tostring(m.inv())",
            "m = matrix.new<float>(120, 120, 0)\nfor i = 0 to 119\n    m.set(i, i, math.pow(2.0, i < 60 ? -20 : 20))\nstr.tostring(m.inv().get(0, 0))",
            "m = matrix.new<float>()\nstr.tostring(m.eigenvalues())",
            "m = matrix.new<float>(2, 2)\nstr.tostring(m.eigenvectors())",
            "m = matrix.new<float>(2, 3, 1)\nstr.tostring(m.eigenvalues())",
        };

        public static void Run(Action<string, bool> check)
        {
            var hours = PineBars.Create(1);
            hours.Add((long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds, 0, 100, 101, 99, 100, 10);
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };

            var logs = new List<string>();
            string failure = Execute(s_values.Select(v => v.Body), hours, symbol, logs);
            if (failure.Length > 0)    // one stops all of them: each alone shows which
            {
                var alone = new List<string>();
                foreach (var (body, _) in s_values)
                {
                    string why = Execute(new[] { body }, hours, symbol, logs);
                    alone.Add(why.Length > 0 ? "] [info] " + why : logs[0]);
                }
                logs = alone;
            }
            check(failure.Length == 0 ? "values: the script runs" : "values: " + failure, failure.Length == 0);
            for (int i = 0; i < s_values.Length; i++)
            {
                string got = i < logs.Count ? logs[i].Substring(logs[i].IndexOf("] [info] ", StringComparison.Ordinal) + 9) : "nothing";
                bool ok = got == s_values[i].Expected;
                string name = s_values[i].Body.Replace("\n", "; ");
                check($"values: {name} is {s_values[i].Expected}" + (ok ? "" : ", got " + got), ok);
            }
            foreach (string body in s_stops)
            {
                string stopped = Execute(new[] { body }, hours, symbol, logs);
                bool ok = stopped.Length > 0 && !stopped.StartsWith("does not compile", StringComparison.Ordinal);
                check($"values: {body.Replace("\n", "; ")} stops" + (ok ? "" : ", got " + (stopped.Length > 0 ? stopped : logs[0])), ok);
            }
        }

        // Runs a script that logs the text of every function; why it does not compile or stops ("" when it runs).
        private static string Execute(IEnumerable<string> bodies, PineBars bars, PineSymbol symbol, List<string> logs)
        {
            var script = new StringBuilder("//@version=6\nindicator(\"values\")\n"
                + "hex(color c) => str.format(\"{0} {1} {2} {3}\", color.r(c), color.g(c), color.b(c), color.t(c))\n");
            var calls = new StringBuilder("if barstate.islast\n");
            int n = 0;
            foreach (string body in bodies)
            {
                script.Append("case").Append(n).Append("() =>\n    ").Append(body.Replace("\n", "\n    ")).Append('\n');
                calls.Append("    log.info(\"{0}\", case").Append(n++).Append("())\n");
            }
            var compiled = PineScriptCompiler.Compile(script.ToString() + calls, "values.pine");
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(5));
            try
            {
                var c = PineRunner.Run(compiled.Factory!, bars, symbol, PineTimeframe.Parse("60"), compiled.Version);
                logs.Clear();
                logs.AddRange(c.Out.Logs);
                return "";
            }
            catch (Exception e)
            {
                return e.Message;
            }
        }
    }
}
