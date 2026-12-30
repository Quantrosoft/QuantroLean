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
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// Rewrites the syntax tree of a Pine v1 to v4 script into the v5 tree the binder checks, keeping the old version's
    /// semantics. Every node keeps its line and column, so diagnostics and the generated code point into the original
    /// source. What the rewrite cannot carry over exactly is reported as unsupported, never approximated.
    /// <para>
    /// Evidence: TradingView's migration guides "To Pine Script version 5" (the renames into the ta/math/request/
    /// ticker/str namespaces and of parameters, study() to indicator(), the split of input() by its `type`, iff()
    /// evaluating both values while the ternary is lazy, offset(x, n) being x[n], the removed rsi(x, y) overload with
    /// a float y = 100 - 100 / (1 + x / y), the default session days "23456" of time() and time_close(),
    /// strategy.long / strategy.short and the barmerge constants being bools, an int input taking a float minval) and
    /// "To Pine Script version 4" (v3 color, input type, plot style, hline style and day-of-week constants without
    /// their namespace, color() for color.new(), period / isintraday / interval / ticker / tickerid / n), and the v4
    /// reference manual for the v4 parameter orders below.
    /// </para>
    /// <para>
    /// v4 built-ins that keep their v4 meaning go to the `v4.*` helpers of the catalog: `v4.iff` (both values
    /// evaluated), `v4.rsi` (the overload is chosen by the type of the second argument), `v4.rma`, `v4.ema` and
    /// `v4.valuewhen` (their length or occurrence keeps the call site's first value), `v4.session` (the v4 default
    /// days). A user name that a rewritten call would hide (`str`, `ta`, `math`, `request`, `ticker`, `v4`) gets the
    /// suffix `_v4`.
    /// </para>
    /// </summary>
    public static class LegacyUpgrader
    {
        /// <summary>The v5 tree of a v1 to v4 script; findings the rewrite cannot carry over go to diagnostics.
        /// <para>
        /// v1 and v2 go the v3 way with the v2 differences of TradingView's migration guides (read 09.12.2026): "To Pine
        /// Script version 2": "Pine Script version 2 is fully backward-compatible with version 1. As a result, all v1
        /// scripts can be converted to v2 by adding the //@version=2 annotation to them"; "To Pine Script version 3":
        /// security()'s fifth parameter `lookahead` is barmerge.lookahead_off in v3 and "barmerge.lookahead_on (which
        /// is the default for Pine Script version 2)", so a v2 security() call gets lookahead_on; a v2 self-referenced
        /// (`s = nz(s[1]) + close`) or forward-referenced variable (`d = nz(f[1])` before `f = e + close`) is rewritten
        /// the guide's way, `s = na` before its first use and `s := nz(s[1]) + close` in place of the declaration
        /// (the guide initializes with 0.0 to give the type and says na works "in some cases"; the binder takes the
        /// type of `x = na` from the assignments, see Binder.NaDeclaration). Only reads through the history operator
        /// with a literal offset of at least 1 are rewritten: the guide's examples read the previous bar, and what v2
        /// gave for the current bar's value before the declaration is not documented, so such a read is refused, as
        /// is a name that is also a built-in variable. v2's implicit conversion of bools to numbers in arithmetic is
        /// applied by the binder (Binder.BinaryResult).
        /// </para>
        /// </summary>
        /// <param name="isBuiltinVariable">true for a name of a v5 built-in variable (the catalog's); a v1/v2 name
        /// read before its declaration that is also a built-in is refused rather than guessed.</param>
        public static ScriptNode Upgrade(ScriptNode script, List<PineDiagnostic> diagnostics, Func<string, bool>? isBuiltinVariable = null) =>
            new Rewriter(script, diagnostics, isBuiltinVariable ?? (_ => false)).Run();

        // v4 function -> v5 function (migration guide to v5, "All variable, function, and parameter name changes").
        private static readonly Dictionary<string, string> s_functions = BuildFunctions();

        private static Dictionary<string, string> BuildFunctions()
        {
            var map = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (var n in new[]
            {
                "alma", "atr", "bb", "bbw", "cci", "cmo", "cog", "dmi", "ema", "hma", "kc", "kcw", "linreg", "macd", "mfi",
                "mom", "rma", "roc", "sar", "sma", "stoch", "supertrend", "swma", "tr", "tsi", "vwap", "vwma", "wma", "wpr",
                "barssince", "change", "correlation", "cross", "crossover", "crossunder", "cum", "dev", "falling", "highest",
                "highestbars", "lowest", "lowestbars", "median", "mode", "percentile_linear_interpolation",
                "percentile_nearest_rank", "percentrank", "pivothigh", "pivotlow", "range", "rising", "stdev", "valuewhen",
                "variance",
            })
                map[n] = "ta." + n;
            foreach (var n in new[]
            {
                "abs", "acos", "asin", "atan", "avg", "ceil", "cos", "exp", "floor", "log", "log10", "max", "min", "pow",
                "random", "round", "round_to_mintick", "sign", "sin", "sqrt", "sum", "tan", "todegrees", "toradians",
            })
                map[n] = "math." + n;
            foreach (var n in new[] { "financial", "quandl", "security", "splits", "dividends", "earnings" })
                map[n] = "request." + n;
            foreach (var n in new[] { "heikinashi", "kagi", "linebreak", "pointfigure", "renko" })
                map[n] = "ticker." + n;
            map["tickerid"] = "ticker.new";
            map["tostring"] = "str.tostring";
            map["tonumber"] = "str.tonumber";
            map["study"] = "indicator";
            map["rsi"] = "v4.rsi";
            map["rma"] = "v4.rma";
            map["ema"] = "v4.ema";
            map["valuewhen"] = "v4.valuewhen";
            map["iff"] = "v4.iff";
            return map;
        }

        // v4 variables -> v5 (migration guide to v5, the ta namespace).
        private static readonly Dictionary<string, string> s_variables = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["accdist"] = "ta.accdist", ["iii"] = "ta.iii", ["nvi"] = "ta.nvi", ["obv"] = "ta.obv", ["pvi"] = "ta.pvi",
            ["pvt"] = "ta.pvt", ["tr"] = "ta.tr", ["vwap"] = "ta.vwap", ["wad"] = "ta.wad", ["wvad"] = "ta.wvad",
        };

        // v3 names without a namespace -> v4 (migration guide to v4, "Renaming of built-in constants, variables, and
        // functions"); applied to v3 scripts only. The input type constants are handled by input().
        private static readonly Dictionary<string, string> s_v3Variables = BuildV3Variables();

        private static Dictionary<string, string> BuildV3Variables()
        {
            var map = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (var c in new[]
            {
                "aqua", "black", "blue", "fuchsia", "gray", "green", "lime", "maroon", "navy", "olive", "orange", "purple",
                "red", "silver", "teal", "white", "yellow",
            })
                map[c] = "color." + c;
            foreach (var s in new[] { "line", "stepline", "histogram", "cross", "area", "columns", "circles", "linebr", "areabr" })
                map[s] = "plot.style_" + s;
            foreach (var s in new[] { "dotted", "dashed", "solid" })
                map[s] = "hline.style_" + s;
            foreach (var d in new[] { "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday" })
                map[d] = "dayofweek." + d;
            foreach (var t in new[] { "isintraday", "isdaily", "isweekly", "ismonthly", "isdwm", "isminutes", "isseconds" })
                map[t] = "timeframe." + t;
            map["period"] = "timeframe.period";
            map["interval"] = "timeframe.multiplier";
            map["ticker"] = "syminfo.ticker";
            map["tickerid"] = "syminfo.tickerid";
            map["n"] = "bar_index";
            return map;
        }

        // The v4 parameter orders (v4 reference manual) of the calls whose v5 order differs: their positional
        // arguments become named ones.
        private static readonly Dictionary<string, string[]> s_v4Orders = new Dictionary<string, string[]>(StringComparer.Ordinal)
        {
            ["study"] = new[] { "title", "shorttitle", "overlay", "format", "precision", "scale", "max_bars_back",
                "max_lines_count", "max_labels_count", "resolution", "resolution_gaps", "max_boxes_count", "explicit_plot_zorder" },
            ["strategy"] = new[] { "title", "shorttitle", "overlay", "format", "precision", "scale", "pyramiding",
                "calc_on_order_fills", "calc_on_every_tick", "max_bars_back", "backtest_fill_limits_assumption",
                "default_qty_type", "default_qty_value", "initial_capital", "currency", "max_lines_count", "max_labels_count",
                "slippage", "commission_type", "commission_value", "process_orders_on_close", "close_entries_rule",
                "margin_long", "margin_short", "max_boxes_count", "explicit_plot_zorder" },
            ["plot"] = new[] { "series", "title", "color", "linewidth", "style", "trackprice", "transp", "histbase", "offset",
                "join", "editable", "show_last", "display" },
            ["plotshape"] = new[] { "series", "title", "style", "location", "color", "transp", "offset", "text", "textcolor",
                "editable", "size", "show_last", "display" },
            ["plotchar"] = new[] { "series", "title", "char", "location", "color", "transp", "offset", "text", "textcolor",
                "editable", "size", "show_last", "display" },
            ["plotarrow"] = new[] { "series", "title", "colorup", "colordown", "transp", "offset", "minheight", "maxheight",
                "editable", "show_last", "display" },
            ["bgcolor"] = new[] { "color", "transp", "offset", "editable", "show_last", "title" },
            // fill(hline1, hline2, color, transp, title, editable, fillgaps) and fill(plot1, plot2, color, transp, title,
            // editable, show_last, fillgaps): the first two stay positional, the seventh is refused (see Fill()).
            ["fill"] = new[] { "", "", "color", "transp", "title", "editable" },
            ["strategy.entry"] = new[] { "id", "long", "qty", "limit", "stop", "oca_name", "oca_type", "comment", "when", "alert_message" },
            ["strategy.order"] = new[] { "id", "long", "qty", "limit", "stop", "oca_name", "oca_type", "comment", "when", "alert_message" },
            ["strategy.exit"] = new[] { "id", "from_entry", "qty", "qty_percent", "profit", "limit", "loss", "stop",
                "trail_price", "trail_points", "trail_offset", "oca_name", "comment", "when", "alert_message" },
            ["strategy.close"] = new[] { "id", "when", "comment", "qty", "qty_percent", "alert_message" },
            ["strategy.close_all"] = new[] { "when", "comment", "alert_message" },
            ["strategy.cancel"] = new[] { "id", "when" },
            ["strategy.cancel_all"] = new[] { "when" },
        };

        /// <summary>The parameters that follow `when` in the signature a function had up to v4: TradingView evaluates the
        /// arguments in the order of that signature, however the call names them (measured, helenananaa/pine-compat-runtime,
        /// MIT, docs/evidence, "close all" 29: strategy.close_all(alert_message=, comment=, when=)).</summary>
        internal static IEnumerable<string> AfterWhen(string function) =>
            s_v4Orders.TryGetValue(function, out var names) ? names.SkipWhile(n => n != "when").Skip(1) : Array.Empty<string>();

        // Renamed parameters, by the v4 function name (migration guide to v5, "Renamed functions and parameters").
        private static readonly Dictionary<string, Dictionary<string, string>> s_parameters = BuildParameters();

        private static Dictionary<string, Dictionary<string, string>> BuildParameters()
        {
            var map = new Dictionary<string, Dictionary<string, string>>(StringComparer.Ordinal);
            void Add(string function, params string[] pairs)
            {
                var m = new Dictionary<string, string>(StringComparer.Ordinal);
                for (int i = 0; i < pairs.Length; i += 2)
                    m[pairs[i]] = pairs[i + 1];
                map[function] = m;
            }
            Add("study", "resolution", "timeframe", "resolution_gaps", "timeframe_gaps");
            Add("strategy.entry", "long", "direction");
            Add("strategy.order", "long", "direction");
            Add("time", "resolution", "timeframe");
            Add("time_close", "resolution", "timeframe");
            Add("security", "resolution", "timeframe");
            Add("nz", "x", "source", "y", "replacement");
            Add("correlation", "source_a", "source1", "source_b", "source2");
            foreach (var f in new[] { "cross", "crossover", "crossunder" })
                Add(f, "x", "source1", "y", "source2");
            foreach (var f in new[] { "cum", "swma", "vwap" })
                Add(f, "x", "source");
            Add("tostring", "x", "value", "y", "format");
            Add("tonumber", "x", "string");
            foreach (var f in new[] { "abs", "ceil", "exp", "floor", "log", "log10", "round", "round_to_mintick", "sign", "sqrt" })
                Add(f, "x", "number");
            foreach (var f in new[] { "acos", "asin", "atan", "cos", "sin", "tan" })
                Add(f, "x", "angle");
            return map;
        }

        // v4 input(): the parameter order by the input's type (v4 reference manual, the six input() overloads); the
        // types without an own overload there (resolution, session, symbol, time, price) take the one of the value
        // they hold.
        private static readonly string[] s_inputNumber = { "defval", "title", "type", "minval", "maxval", "confirm", "step", "options", "tooltip", "inline", "group" };
        private static readonly string[] s_inputBoolColor = { "defval", "title", "type", "confirm", "tooltip", "inline", "group" };
        private static readonly string[] s_inputString = { "defval", "title", "type", "confirm", "options", "tooltip", "inline", "group" };
        private static readonly string[] s_inputSource = { "defval", "title", "type", "inline", "group", "tooltip" };

        private static readonly Dictionary<string, string> s_inputFunctions = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["bool"] = "input.bool", ["color"] = "input.color", ["float"] = "input.float", ["integer"] = "input.int",
            ["resolution"] = "input.timeframe", ["session"] = "input.session", ["source"] = "input.source",
            ["string"] = "input.string", ["symbol"] = "input.symbol", ["time"] = "input.time", ["price"] = "input.price",
        };

        private static readonly HashSet<string> s_sources = new HashSet<string>(StringComparer.Ordinal)
        {
            "open", "high", "low", "close", "volume", "hl2", "hlc3", "ohlc4", "hlcc4",
        };

        // Positions of `gaps` and `lookahead` (-1: none) in the v4 request functions. The migration guide to v5 lists
        // them as renamed into `request.*` only (security also renames `resolution`), so the v5 reference's orders hold:
        // request.security(symbol, timeframe, expression, gaps, lookahead, ...), request.financial(symbol, financial_id,
        // period, gaps, ...), request.quandl(ticker, gaps, index, ...), request.splits / dividends / earnings(ticker,
        // field, gaps, lookahead, ...).
        private static readonly Dictionary<string, (int Gaps, int Lookahead)> s_barmerge = new Dictionary<string, (int, int)>(StringComparer.Ordinal)
        {
            ["security"] = (3, 4), ["financial"] = (3, -1), ["quandl"] = (1, -1),
            ["splits"] = (2, 3), ["dividends"] = (2, 3), ["earnings"] = (2, 3),
        };

        // Label styles that published v4 scripts use (17 scripts of the corpus) but no TradingView reference lists;
        // the v4 and v5 references name the documented label.style_label_up / label.style_label_down. The shape of a
        // label is drawing only: Pine has no function that reads a label's style back (label.get_text / get_x / get_y
        // are the only getters), so it changes no value of a script.
        private static readonly Dictionary<string, string> s_labelStyles = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["style_labelup"] = "style_label_up", ["style_labeldown"] = "style_label_down",
        };

        // Namespaces the rewrite writes: a user name equal to one of them would hide the built-ins.
        private static readonly HashSet<string> s_protected = new HashSet<string>(StringComparer.Ordinal)
        {
            "ta", "math", "str", "request", "ticker", "v4",
        };

        private sealed class Rewriter
        {
            private readonly ScriptNode _script;
            private readonly List<PineDiagnostic> _diagnostics;
            private readonly int _version;
            private readonly HashSet<string> _userFunctions = new HashSet<string>(StringComparer.Ordinal);
            private readonly List<HashSet<string>> _scopes = new List<HashSet<string>>();
            // v1/v2: the names the script declares at its top level, to find the ones used before their declaration
            private readonly HashSet<string> _topLevelNames = new HashSet<string>(StringComparer.Ordinal);
            // v1/v2: the top-level declarations of one name (not a tuple), which a read through history may precede
            private readonly Dictionary<string, VariableDeclaration> _hoistable = new Dictionary<string, VariableDeclaration>(StringComparer.Ordinal);
            // v1/v2: the names read through history before their declaration ends, with the index of the first
            // top-level statement that reads one (its `x = na` goes before it)
            private readonly Dictionary<string, int> _hoisted = new Dictionary<string, int>(StringComparer.Ordinal);
            private readonly Func<string, bool> _isBuiltinVariable;
            // v4: top-level variables that hold an input type constant (`bool_ = input.bool`), declared once, with the
            // constant's kind ("bool"); see Run
            private readonly Dictionary<string, string> _inputTypeAliases = new Dictionary<string, string>(StringComparer.Ordinal);
            private Statement? _topStatement;
            private int _topIndex;

            public Rewriter(ScriptNode script, List<PineDiagnostic> diagnostics, Func<string, bool> isBuiltinVariable)
            {
                _script = script;
                _diagnostics = diagnostics;
                _version = script.Version ?? 1;
                _isBuiltinVariable = isBuiltinVariable;
            }

            public ScriptNode Run()
            {
                var result = new ScriptNode { FileName = _script.FileName, Version = 5, UpgradedFrom = _version, Line = _script.Line, Column = _script.Column };
                var repeated = new HashSet<string>(StringComparer.Ordinal);
                foreach (var statement in _script.Statements)
                {
                    if (statement is FunctionDefinition f)
                        _userFunctions.Add(f.Name);
                    else if (_version <= 2 && statement is VariableDeclaration v)
                    {
                        foreach (var name in v.Names)
                            if (!_topLevelNames.Add(name))
                                repeated.Add(name);
                        if (!v.IsTuple && v.Names.Count == 1 && v.Type is null && v.Mode == DeclarationMode.None)
                            _hoistable[v.Names[0]] = v;
                    }
                }
                foreach (var name in repeated)
                    _hoistable.Remove(name);
                // A v4 script that stores an input type constant in a variable and passes the variable as the `type`
                // of input() (`bool_ = input.bool` ... `input(true, type=bool_, ...)`, pynecore-strategies
                // volume_profile_free_ultra_sli_100_levels_value_area_vwap_rrb_W5N54CeR.pine:169, compiled on
                // TradingView) passes the constant itself: a variable declared once with a constant carries it. The
                // declaration is dropped; any other use of the variable is refused (the constants' v4 values are not
                // documented, see Member()).
                var declaredCount = _script.Statements.OfType<VariableDeclaration>().SelectMany(v => v.Names)
                    .GroupBy(n => n, StringComparer.Ordinal).ToDictionary(g => g.Key, g => g.Count(), StringComparer.Ordinal);
                foreach (var statement in _script.Statements)
                    if (statement is VariableDeclaration { IsTuple: false, Type: null, Mode: DeclarationMode.None, Names.Count: 1 } alias
                        && alias.Initializer is MemberAccessExpression { Target: NameExpression { Name: "input" }, Member: var kind }
                        && s_inputFunctions.ContainsKey(kind) && declaredCount[alias.Names[0]] == 1)
                        _inputTypeAliases[alias.Names[0]] = kind;
                _scopes.Add(new HashSet<string>(StringComparer.Ordinal));
                foreach (var statement in _script.Statements)
                {
                    if (statement is VariableDeclaration { Names.Count: 1 } a && _inputTypeAliases.ContainsKey(a.Names[0])
                        && a.Initializer is MemberAccessExpression { Target: NameExpression { Name: "input" } })
                        continue;
                    _topStatement = statement;
                    _topIndex = result.Statements.Count;
                    result.Statements.Add(Stmt(statement));
                }
                // `x = na` before the first statement that reads x through history (inserted from the back, so the
                // indexes stay valid)
                foreach (var (name, index) in _hoisted.OrderByDescending(e => e.Value))
                {
                    var at = _hoistable[name];
                    var declaration = At(new VariableDeclaration { Initializer = At(new NameExpression { Name = "na" }, at) }, at);
                    declaration.Names.Add(UserName(name));
                    result.Statements.Insert(index, declaration);
                }
                return result;
            }

            /// <summary>v1/v2: a read `x[n]` (literal n of at least 1) of a top-level variable whose declaration has
            /// not ended yet; null when <paramref name="h"/> is not one.</summary>
            private Expression? Hoisted(HistoryExpression h)
            {
                if (_version > 2 || h.Target is not NameExpression n || IsDeclared(n.Name) || !_hoistable.ContainsKey(n.Name)
                    || s_variables.ContainsKey(n.Name) || s_v3Variables.ContainsKey(n.Name) || _isBuiltinVariable(n.Name)
                    || h.Offset is not LiteralExpression { Kind: LiteralKind.Int } offset
                    || !int.TryParse(offset.Text, System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out int bars)
                    || bars < 1)
                    return null;
                _hoisted.TryAdd(n.Name, _topIndex);
                return At(new HistoryExpression { Target = At(new NameExpression { Name = UserName(n.Name) }, n), Offset = Expr(h.Offset) }, h);
            }

            // --- helpers ------------------------------------------------------------------------------------------

            private void Unsupported(SyntaxNode node, string message) =>
                _diagnostics.Add(new PineDiagnostic
                {
                    File = _script.FileName,
                    Line = node.Line,
                    Column = node.Column,
                    Severity = DiagnosticSeverity.Unsupported,
                    Message = $"Pine v{_version}: {message}",
                });

            private static T At<T>(T node, SyntaxNode from) where T : SyntaxNode
            {
                node.Line = from.Line;
                node.Column = from.Column;
                return node;
            }

            /// <summary>`a.b.c` as a member access chain, placed at <paramref name="from"/>.</summary>
            private static Expression Dotted(string name, SyntaxNode from)
            {
                var parts = name.Split('.');
                Expression e = At(new NameExpression { Name = parts[0] }, from);
                for (int i = 1; i < parts.Length; i++)
                    e = At(new MemberAccessExpression { Target = e, Member = parts[i] }, from);
                return e;
            }

            private static LiteralExpression Bool(bool value, SyntaxNode from) =>
                At(new LiteralExpression { Kind = LiteralKind.Bool, Text = value ? "true" : "false" }, from);

            private bool IsDeclared(string name)
            {
                for (int i = _scopes.Count - 1; i >= 0; i--)
                    if (_scopes[i].Contains(name))
                        return true;
                return false;
            }

            private void Declare(string name) => _scopes[^1].Add(name);

            /// <summary>A user name as written in v5: one that would hide a namespace of the rewrite gets `_v4`.</summary>
            private static string UserName(string name) => s_protected.Contains(name) ? name + "_v4" : name;

            /// <summary>The dotted name of a callee made of names only (`strategy.entry`), else null.</summary>
            private static string? CalleeName(Expression callee) => callee switch
            {
                NameExpression n => n.Name,
                MemberAccessExpression { Target: var t } m when CalleeName(t) is string prefix => prefix + "." + m.Member,
                _ => null,
            };

            private static string RootName(string dotted)
            {
                int dot = dotted.IndexOf('.');
                return dot < 0 ? dotted : dotted.Substring(0, dot);
            }

            // --- statements ---------------------------------------------------------------------------------------

            private Statement Stmt(Statement s)
            {
                Statement r;
                switch (s)
                {
                    case VariableDeclaration v when _version <= 2 && ReferenceEquals(v, _topStatement) && !v.IsTuple && v.Names.Count == 1
                                                    && _hoistable.TryGetValue(v.Names[0], out var hoistable) && ReferenceEquals(hoistable, v):
                    {
                        // read through history before its declaration ended: declared `x = na` earlier (see Run)
                        var init = Expr(v.Initializer);
                        Declare(v.Names[0]);
                        if (_hoisted.ContainsKey(v.Names[0]))
                            r = new Reassignment { Target = At(new NameExpression { Name = UserName(v.Names[0]) }, v), Value = init };
                        else
                        {
                            var plain = new VariableDeclaration { IsExport = v.IsExport, Mode = v.Mode, Qualifier = v.Qualifier, Type = v.Type, Initializer = init };
                            plain.Names.Add(UserName(v.Names[0]));
                            r = plain;
                        }
                        break;
                    }
                    case VariableDeclaration v:
                    {
                        var init = Expr(v.Initializer);
                        var d = new VariableDeclaration
                        {
                            IsExport = v.IsExport, Mode = v.Mode, Qualifier = v.Qualifier, Type = v.Type, IsTuple = v.IsTuple,
                            Initializer = init,
                        };
                        foreach (var name in v.Names)
                        {
                            d.Names.Add(UserName(name));
                            Declare(name);
                        }
                        r = d;
                        break;
                    }
                    case Reassignment a:
                        r = new Reassignment { Target = Expr(a.Target), Value = Expr(a.Value) };
                        break;
                    case CompoundAssignment c:
                        r = new CompoundAssignment { Target = Expr(c.Target), Operator = c.Operator, Value = Expr(c.Value) };
                        break;
                    case FunctionDefinition f:
                    {
                        _scopes.Add(new HashSet<string>(f.Parameters.Select(p => p.Name), StringComparer.Ordinal));
                        var parameters = f.Parameters.Select(p => At(new Parameter
                        {
                            Qualifier = p.Qualifier, Type = p.Type, Name = UserName(p.Name),
                            Default = p.Default is null ? null : Expr(p.Default),
                        }, p)).ToList();
                        var body = BlockOf(f.Body, newScope: false);
                        _scopes.RemoveAt(_scopes.Count - 1);
                        r = new FunctionDefinition
                        {
                            IsExport = f.IsExport, IsMethod = f.IsMethod, Name = UserName(f.Name), Parameters = parameters, Body = body,
                        };
                        break;
                    }
                    case ExpressionStatement e:
                        r = new ExpressionStatement { Expression = Expr(e.Expression) };
                        break;
                    case BreakStatement:
                        r = new BreakStatement();
                        break;
                    case ContinueStatement:
                        r = new ContinueStatement();
                        break;
                    default:
                        // types, enums and imports do not exist before v5: the binder reports them as written
                        return s;
                }
                r.Line = s.Line;
                r.Column = s.Column;
                r.Annotations = s.Annotations;
                return r;
            }

            private Block BlockOf(Block b, bool newScope = true)
            {
                if (newScope)
                    _scopes.Add(new HashSet<string>(StringComparer.Ordinal));
                var result = At(new Block(), b);
                foreach (var statement in b.Statements)
                    result.Statements.Add(Stmt(statement));
                if (newScope)
                    _scopes.RemoveAt(_scopes.Count - 1);
                return result;
            }

            // --- expressions --------------------------------------------------------------------------------------

            private Expression Expr(Expression e)
            {
                Expression r;
                switch (e)
                {
                    case LiteralExpression:
                        return e;
                    case NameExpression n:
                        return Name(n);
                    case BinaryExpression x:
                        r = new BinaryExpression { Left = Expr(x.Left), Operator = x.Operator, Right = Expr(x.Right) };
                        break;
                    case UnaryExpression x:
                        r = new UnaryExpression { Operator = x.Operator, Operand = Expr(x.Operand) };
                        break;
                    case ConditionalExpression x:
                        r = new ConditionalExpression { Condition = Expr(x.Condition), WhenTrue = Expr(x.WhenTrue), WhenFalse = Expr(x.WhenFalse) };
                        break;
                    case MemberAccessExpression m:
                        return Member(m);
                    case HistoryExpression h:
                        if (Hoisted(h) is Expression hoisted)
                            return hoisted;
                        r = new HistoryExpression { Target = Expr(h.Target), Offset = Expr(h.Offset) };
                        break;
                    case CallExpression c:
                        return Call(c);
                    case TupleExpression t:
                    {
                        var tuple = new TupleExpression();
                        foreach (var element in t.Elements)
                            tuple.Elements.Add(Expr(element));
                        r = tuple;
                        break;
                    }
                    case IfExpression i:
                        r = new IfExpression { Condition = Expr(i.Condition), Then = BlockOf(i.Then), Else = i.Else is null ? null : BlockOf(i.Else), ElseIf = i.ElseIf };
                        break;
                    case ForToExpression f:
                    {
                        var from = Expr(f.From);
                        var to = Expr(f.To);
                        var step = f.Step is null ? null : Expr(f.Step);
                        _scopes.Add(new HashSet<string>(StringComparer.Ordinal) { f.Counter });
                        var body = BlockOf(f.Body, newScope: false);
                        _scopes.RemoveAt(_scopes.Count - 1);
                        r = new ForToExpression
                        {
                            CounterMode = f.CounterMode, CounterType = f.CounterType, Counter = UserName(f.Counter),
                            From = from, To = to, Step = step, Body = body,
                        };
                        break;
                    }
                    case ForInExpression f:
                    {
                        var iterable = Expr(f.Iterable);
                        _scopes.Add(new HashSet<string>(f.Targets, StringComparer.Ordinal));
                        var body = BlockOf(f.Body, newScope: false);
                        _scopes.RemoveAt(_scopes.Count - 1);
                        var loop = new ForInExpression { CounterMode = f.CounterMode, CounterType = f.CounterType, Iterable = iterable, Body = body };
                        loop.Targets.AddRange(f.Targets.Select(UserName));
                        r = loop;
                        break;
                    }
                    case WhileExpression w:
                        r = new WhileExpression { Condition = Expr(w.Condition), Body = BlockOf(w.Body) };
                        break;
                    case SwitchExpression s:
                    {
                        var sw = new SwitchExpression { Subject = s.Subject is null ? null : Expr(s.Subject) };
                        foreach (var c in s.Cases)
                            sw.Cases.Add(At(new SwitchCase { Pattern = c.Pattern is null ? null : Expr(c.Pattern), Body = BlockOf(c.Body) }, c));
                        r = sw;
                        break;
                    }
                    default:
                        return e;
                }
                return At(r, e);
            }

            private Expression Name(NameExpression n)
            {
                if (IsDeclared(n.Name))
                    return s_protected.Contains(n.Name) ? At(new NameExpression { Name = UserName(n.Name) }, n) : n;
                if (_version <= 3 && n.Name == "bar_index")
                {
                    _diagnostics.Add(new PineDiagnostic
                    {
                        File = _script.FileName, Line = n.Line, Column = n.Column, Severity = DiagnosticSeverity.Error,
                        Message = $"undeclared identifier 'bar_index': it is `n` in v{_version}",
                    });
                    return n;
                }
                if (_inputTypeAliases.TryGetValue(n.Name, out var aliased))
                {
                    Unsupported(n, $"'{n.Name}', which holds the input type constant 'input.{aliased}', used other than as the `type` argument of input()");
                    return At(new LiteralExpression { Kind = LiteralKind.String, Text = "" }, n);
                }
                if (_version <= 2 && _topLevelNames.Contains(n.Name))
                    Unsupported(n, $"'{n.Name}' is read before its declaration ends other than as `{n.Name}[n]` with a literal n of at least 1 (a self- or forward-referenced variable, removed in v3; what v2 gave there is not documented)");
                if (_version <= 3 && s_v3Variables.TryGetValue(n.Name, out var v4Name))
                    return Dotted(v4Name, n);
                if (s_variables.TryGetValue(n.Name, out var v5Name))
                    return Dotted(v5Name, n);
                return n;
            }

            private Expression Member(MemberAccessExpression m)
            {
                // v4: strategy.long and strategy.short are bools (migration guide to v5: `strategy.close("Short",
                // strategy.long)` passes true to `when`); as a direction see Direction().
                if (m.Target is NameExpression { Name: "strategy" } && m.Member is "long" or "short")
                {
                    // In v1 to v3 neither is a bool: both count as true and equal neither true nor false (measured on TradingView,
                    // helenananaa/pine-compat-runtime, MIT, docs/evidence, "legacy direction" 28); as `when` see Call().
                    if (_version <= 3)
                        Unsupported(m, $"strategy.{m.Member} other than as the direction of an order");
                    return Bool(m.Member == "long", m);
                }
                if (m.Target is NameExpression { Name: "input" })
                {
                    // Their v4 values are not documented (migration guide to v5, "Undeclared identifier
                    // 'input.%input_name%'"); the script is refused, and an empty string stands in so that binding goes on.
                    Unsupported(m, $"the input type constant 'input.{m.Member}' outside the `type` argument of input()");
                    return At(new LiteralExpression { Kind = LiteralKind.String, Text = "" }, m);
                }
                // Migration guide to v5, "Some function parameters now require built-in arguments": in v4 "the value of
                // barmerge.lookahead_on was true"; the other barmerge constants are the same bools (the _on ones true,
                // the _off ones false). As bools they also work where a v4 script stores them in a variable or passes
                // one kind where the other is expected (see Barmerge()).
                if (m.Target is NameExpression { Name: "barmerge" } && (m.Member.EndsWith("_on", StringComparison.Ordinal) || m.Member.EndsWith("_off", StringComparison.Ordinal)))
                    return Bool(m.Member.EndsWith("_on", StringComparison.Ordinal), m);
                if (m.Target is NameExpression { Name: "label" } && s_labelStyles.TryGetValue(m.Member, out var style))
                    return Dotted("label." + style, m);
                // Before v5 there are no fields and no methods: the target of a member access is always a namespace,
                // even where a user variable has the same name (a published v4 script calls str.split(str, "") with a
                // variable `str`).
                return m.Target is NameExpression ? m : At(new MemberAccessExpression { Target = Expr(m.Target), Member = m.Member }, m);
            }

            // --- calls --------------------------------------------------------------------------------------------

            private Expression Call(CallExpression c)
            {
                if (c.Misplaced is { } misplaced)
                    _diagnostics.Add(new PineDiagnostic
                    {
                        File = _script.FileName,
                        Line = misplaced.Line,
                        Column = misplaced.Column,
                        Severity = DiagnosticSeverity.Error,
                        Message = CallExpression.MisplacedMessage,
                    });
                string? name = CalleeName(c.Callee);
                if (name is null)
                    return Generic(c, Expr(c.Callee), Args(c));
                // Only a user function hides a built-in: variables and functions have separate names in Pine (`rsi =
                // rsi(close, 14)` is a published v4 line), and a dotted call is always a namespace (see Member()).
                if (_userFunctions.Contains(name))
                    return Generic(c, At(new NameExpression { Name = UserName(name) }, c.Callee), Args(c));

                if (_version <= 3 && name == "color")
                    return Generic(c, Dotted("color.new", c.Callee), Args(c));
                switch (name)
                {
                    case "input":
                        return Input(c);
                    case "offset":
                        return Offset(c);
                    case "fill" when c.Arguments.Count(a => a.Name is null) >= 7:
                        Unsupported(c, "fill() with seven or more positional arguments (the plot and hline forms differ there)");
                        break;
                }

                var args = Named(name, c);
                if (s_parameters.TryGetValue(name, out var renames))
                    args = args.Select(a => (a.Name is not null && renames.TryGetValue(a.Name, out var v5) ? v5 : a.Name, a.Value, a.At)).ToList();

                // Values whose v4 type differs from v5.
                var result = new List<(string? Name, Expression Value, SyntaxNode At)>();
                for (int i = 0; i < args.Count; i++)
                {
                    var (argName, value, at) = args[i];
                    int position = argName is null ? args.Take(i).Count(a => a.Name is null) : -1;
                    if (name is "strategy.entry" or "strategy.order" && (argName == "direction" || position == 1))
                        value = Direction(value);
                    // Its own meaning up to v3, where it is no bool elsewhere (Member()): `when = strategy.short` holds the order
                    // back, `strategy.long` lets it go (measured, helenananaa/pine-compat-runtime, "legacy direction" 28: the
                    // lists of trades of the two v3 strategies)
                    else if (_version <= 3 && argName == "when" && value is MemberAccessExpression { Target: NameExpression { Name: "strategy" }, Member: "long" or "short" } held)
                        value = Bool(held.Member == "long", held);
                    else if (s_barmerge.TryGetValue(name, out var slots) && (argName is null ? position == slots.Gaps : argName == "gaps"))
                        value = Barmerge(value, "gaps");
                    else if (s_barmerge.TryGetValue(name, out slots) && (argName is null ? position == slots.Lookahead : argName == "lookahead"))
                        value = Barmerge(value, "lookahead");
                    else if (name is "time" or "time_close" && (argName == "session" || position == 1))
                        value = Session(Expr(value), value);
                    else if (name == "strategy" && argName == "linktoseries")
                    {
                        // v4 strategy() takes linktoseries (published v4 scripts pass it), v5's does not. It only keeps
                        // the strategy on the chart's pane and price scale (v5 reference of indicator(): "the indicator
                        // will be always on the same pane and same price scale with the main series"): no value changes.
                        continue;
                    }
                    else if (argName == "display" && value is not MemberAccessExpression { Target: NameExpression { Name: "display" } })
                    {
                        // v4's display constants were ints like the styles (migration guide to v5); their values are not
                        // documented, and display decides which plots a chart export holds.
                        Unsupported(value, $"{name}() with a display that is not a display.* constant (v4's int values of display are not documented)");
                        continue;
                    }
                    else if (name is "plot" or "hline" && argName is "style" or "linestyle" && !IsStyleConstant(value, name))
                    {
                        // v4's plot and hline styles are ints (migration guide to v5, "Invalid argument 'style' /
                        // 'linestyle'"), v5's are typed constants. The style only chooses how TradingView draws the
                        // line; the runtime records a plot's values, never its style (PineRuntime Library/Plots.cs,
                        // plot() and hline()), so an int style is dropped instead of guessed.
                        continue;
                    }
                    else
                        value = Expr(value);
                    result.Add((argName, value, at));
                }

                // v2's security() looks ahead unless told otherwise (migration guide to v3), v3's does not
                if (_version <= 2 && name == "security" && !args.Any(a => a.Name == "lookahead") && args.Count(a => a.Name is null) <= s_barmerge["security"].Lookahead)
                    result.Add(("lookahead", Dotted("barmerge.lookahead_on", c), c));
                var callee = Dotted(s_functions.TryGetValue(name, out var v5Name) ? v5Name : name, c.Callee);
                return Build(c, callee, result);
            }

            /// <summary>A plot style constant for plot(), an hline style constant for hline().</summary>
            private static bool IsStyleConstant(Expression value, string function) =>
                value is MemberAccessExpression { Target: NameExpression { Name: var ns }, Member: var member }
                && ns == function && member.StartsWith("style_", StringComparison.Ordinal);

            private List<(string? Name, Expression Value, SyntaxNode At)> Args(CallExpression c) =>
                c.Arguments.Select(a => (a.Name, a.Value, (SyntaxNode)a)).ToList();

            /// <summary>The arguments of a call with a v4 order that differs from v5: every positional one named.</summary>
            private List<(string? Name, Expression Value, SyntaxNode At)> Named(string name, CallExpression c)
            {
                var args = Args(c);
                if (!s_v4Orders.TryGetValue(name, out var order))
                    return args;
                int position = 0;
                for (int i = 0; i < args.Count; i++)
                {
                    if (args[i].Name is not null)
                        continue;
                    if (position < order.Length && order[position].Length > 0)
                        args[i] = (order[position], args[i].Value, args[i].At);
                    position++;
                }
                // measured, helenananaa/pine-compat-runtime, "close all" 29: v3 has no comment, v4 no immediately and no disable_alert
                if (name == "strategy.close_all" && args.FirstOrDefault(a => !order.Take(_version <= 3 ? 1 : 3).Contains(a.Name)) is { At: not null } extra)
                    _diagnostics.Add(new PineDiagnostic
                    {
                        File = c.SourceFile ?? _script.FileName, Line = extra.At.Line, Column = extra.At.Column, Severity = DiagnosticSeverity.Error,
                        Message = $"strategy.close_all() has no parameter '{extra.Name}' in v{_version}",
                    });
                return args;
            }

            private Expression Generic(CallExpression c, Expression callee, List<(string? Name, Expression Value, SyntaxNode At)> args) =>
                Build(c, callee, args.Select(a => (a.Name, Expr(a.Value), a.At)).ToList());

            private static Expression Build(CallExpression c, Expression callee, List<(string? Name, Expression Value, SyntaxNode At)> args)
            {
                var call = At(new CallExpression { Callee = callee, TypeArguments = c.TypeArguments }, c);
                foreach (var (argName, value, at) in args)
                    call.Arguments.Add(At(new Argument { Name = argName, Value = value }, at));
                return call;
            }

            /// <summary>strategy.entry / strategy.order `long` (a bool in v4) as a v5 direction.</summary>
            private Expression Direction(Expression value)
            {
                if (value is MemberAccessExpression { Target: NameExpression { Name: "strategy" }, Member: "long" or "short" })
                    return Dotted("strategy." + ((MemberAccessExpression)value).Member, value);
                if (value is LiteralExpression { Kind: LiteralKind.Bool } literal)
                    return Dotted(literal.Text == "true" ? "strategy.long" : "strategy.short", value);
                if (value is ConditionalExpression choice)
                    return At(new ConditionalExpression { Condition = Expr(choice.Condition), WhenTrue = Direction(choice.WhenTrue), WhenFalse = Direction(choice.WhenFalse) }, value);
                return At(new ConditionalExpression
                {
                    Condition = Expr(value), WhenTrue = Dotted("strategy.long", value), WhenFalse = Dotted("strategy.short", value),
                }, value);
            }

            /// <summary>gaps / lookahead of the request functions: v4 takes a bool as well as the barmerge constant
            /// (migration guide to v5, "Some function parameters now require built-in arguments"); v4.gaps /
            /// v4.lookahead take either, so a variable holding either kind passes too.</summary>
            private Expression Barmerge(Expression value, string kind)
            {
                if (value is MemberAccessExpression { Target: NameExpression { Name: "barmerge" }, Member: var member })
                    return Dotted($"barmerge.{kind}_{(member.EndsWith("_on", StringComparison.Ordinal) ? "on" : "off")}", value);
                if (value is LiteralExpression { Kind: LiteralKind.Bool } literal)
                    return Dotted($"barmerge.{kind}_{(literal.Text == "true" ? "on" : "off")}", value);
                var call = At(new CallExpression { Callee = Dotted("v4." + kind, value) }, value);
                call.Arguments.Add(At(new Argument { Value = Expr(value) }, value));
                return call;
            }

            /// <summary>time() / time_close()'s session with v4's default days (v4.session adds ":23456" when the
            /// string names no days).</summary>
            private static Expression Session(Expression value, SyntaxNode at)
            {
                var call = At(new CallExpression { Callee = Dotted("v4.session", at) }, at);
                call.Arguments.Add(At(new Argument { Value = value }, at));
                return call;
            }

            /// <summary>offset(source, offset) = source[offset].</summary>
            private Expression Offset(CallExpression c)
            {
                Expression? source = null, offset = null;
                int position = 0;
                foreach (var a in c.Arguments)
                {
                    string key = a.Name ?? (position++ == 0 ? "source" : "offset");
                    if (key == "source")
                        source = a.Value;
                    else if (key == "offset")
                        offset = a.Value;
                }
                if (source is null || offset is null)
                {
                    Unsupported(c, "offset() without its two arguments");
                    return Generic(c, Expr(c.Callee), Args(c));
                }
                return At(new HistoryExpression { Target = Expr(source), Offset = Expr(offset) }, c);
            }

            /// <summary>v4 input() as the v5 input.*() of its type: the `type` argument names it (`input.integer`;
            /// v3 `integer`), else the default value's kind. Positional arguments follow the v4 order of that type.</summary>
            private Expression Input(CallExpression c)
            {
                var raw = Args(c);
                Expression? typeValue = raw.FirstOrDefault(a => a.Name == "type").Value
                    ?? (raw.Count(a => a.Name is null) >= 3 ? raw.Where(a => a.Name is null).ElementAt(2).Value : null);
                Expression? defval = raw.FirstOrDefault(a => a.Name == "defval").Value ?? raw.FirstOrDefault(a => a.Name is null).Value;

                string? kind = null;
                if (typeValue is not null)
                {
                    kind = typeValue switch
                    {
                        MemberAccessExpression { Target: NameExpression { Name: "input" }, Member: var m } => m,
                        NameExpression { Name: var alias } when !IsDeclared(alias) && _inputTypeAliases.TryGetValue(alias, out var aliased) => aliased,
                        NameExpression { Name: var v3 } when _version <= 3 && !IsDeclared(v3) => v3,
                        _ => null,
                    };
                    if (kind is null || !s_inputFunctions.ContainsKey(kind))
                    {
                        Unsupported(typeValue, "an input() whose `type` is not one of the input.* constants");
                        return Generic(c, Expr(c.Callee), raw);
                    }
                }
                else if (defval is not null)
                    kind = KindOf(defval);

                string[] order = kind switch
                {
                    "bool" or "color" => s_inputBoolColor,
                    "string" or "resolution" or "session" or "symbol" => s_inputString,
                    "source" => s_inputSource,
                    _ => s_inputNumber,
                };
                if (kind is null && raw.Count(a => a.Name is null) > 2)
                {
                    Unsupported(c, "an input() without a `type` whose default value's type is only known after binding, with more than two positional arguments");
                    return Generic(c, Expr(c.Callee), raw);
                }

                var keyed = new List<(string Key, Expression Value, SyntaxNode At)>();
                int position = 0;
                foreach (var (argName, value, at) in raw)
                {
                    string key = argName ?? (position < order.Length ? order[position] : "");
                    if (argName is null)
                        position++;
                    if (key.Length == 0)
                    {
                        Unsupported(at, "an input() with more positional arguments than v4 takes");
                        return Generic(c, Expr(c.Callee), raw);
                    }
                    keyed.Add((key, value, at));
                }
                bool hasOptions = keyed.Any(a => a.Key == "options");

                var args = new List<(string? Name, Expression Value, SyntaxNode At)>();
                foreach (var (key, value, at) in keyed)
                {
                    if (key == "type")
                        continue;
                    // v4 takes minval / maxval / step next to options; v5 has no input.int / input.float overload with
                    // both. With options the input dialog offers only the list, so the bounds have nothing to bound.
                    if (hasOptions && key is "minval" or "maxval" or "step")
                        continue;
                    var v = Expr(value);
                    // Migration guide to v5: v4 takes a float minval (maxval, step) for an int input, v5 an int. The
                    // value of an int input is an int, and an int is >= 1.5 exactly when it is >= 2: a fractional minval
                    // becomes its ceiling, a fractional maxval its floor, so the bound keeps the same ints. A step only
                    // moves the input dialog's arrows (it never changes the default value a run takes); a fractional
                    // step of an int input has no int equivalent and is left out.
                    if (kind == "integer" && key is "minval" or "maxval" or "step" && FloatLiteral(v) is double d)
                    {
                        if (key == "step" && d != Math.Floor(d))
                            continue;
                        double bound = key == "maxval" ? Math.Floor(d) : Math.Ceiling(d);
                        var number = At(new LiteralExpression { Kind = LiteralKind.Int, Text = Math.Abs(bound).ToString("0", CultureInfo.InvariantCulture) }, v);
                        v = bound < 0 ? At(new UnaryExpression { Operator = UnaryOperator.Minus, Operand = number }, v) : number;
                    }
                    args.Add((key, v, at));
                }
                string function = kind is not null && s_inputFunctions.TryGetValue(kind, out var f5) ? f5 : "input";
                return Build(c, Dotted(function, c.Callee), args);
            }

            /// <summary>The value of a float literal, also with a sign in front; null for anything else.</summary>
            private static double? FloatLiteral(Expression e) => e switch
            {
                LiteralExpression { Kind: LiteralKind.Float } f => double.Parse(f.Text, CultureInfo.InvariantCulture),
                UnaryExpression { Operator: UnaryOperator.Minus, Operand: LiteralExpression { Kind: LiteralKind.Float } f } => -double.Parse(f.Text, CultureInfo.InvariantCulture),
                UnaryExpression { Operator: UnaryOperator.Plus, Operand: LiteralExpression { Kind: LiteralKind.Float } f } => double.Parse(f.Text, CultureInfo.InvariantCulture),
                _ => null,
            };

            /// <summary>The input type of a default value as v4 infers it, or null when only binding can tell.</summary>
            private string? KindOf(Expression defval) => defval switch
            {
                LiteralExpression { Kind: LiteralKind.Int } => "integer",
                LiteralExpression { Kind: LiteralKind.Float } => "float",
                LiteralExpression { Kind: LiteralKind.Bool } => "bool",
                LiteralExpression { Kind: LiteralKind.String } => "string",
                LiteralExpression { Kind: LiteralKind.Color } => "color",
                UnaryExpression { Operand: LiteralExpression { Kind: LiteralKind.Int } } => "integer",
                UnaryExpression { Operand: LiteralExpression { Kind: LiteralKind.Float } } => "float",
                MemberAccessExpression { Target: NameExpression { Name: "color" } } => "color",
                CallExpression { Callee: MemberAccessExpression { Target: NameExpression { Name: "color" } } } => "color",
                NameExpression { Name: var n } when s_sources.Contains(n) && !IsDeclared(n) => "source",
                NameExpression { Name: var n } when _version <= 3 && s_v3Variables.TryGetValue(n, out var v) && v.StartsWith("color.", StringComparison.Ordinal) && !IsDeclared(n) => "color",
                _ => null,
            };
        }
    }
}
