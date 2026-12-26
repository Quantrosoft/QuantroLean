# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""EasyLanguage to C#: translate the strategies of an EasyLanguage file into studies of the MultiCharts .NET shim
(src/MultiChartsShim), which then compile and run like any MultiCharts .NET strategy (tools/MultiChartsCorpus).

  python -I -B el_translate.py <file.els> <out.cs> [<folder>]     (prints one line per study: strategy / function / skipped)

Every strategy of the file (a study with an order statement) becomes a `SignalObject` class `El_<name>`; every function
it calls (a study of the same file whose name it calls) a `FunctionSeries<double>` class `ElF_<name>`, one object per
call site as EasyLanguage keeps a function's history per call. Indicators are not translated.

How EasyLanguage maps onto the shim:
- A variable is a `VariableSeries` (it keeps its value from bar to bar and can be read bars back); an array an
  `ElArray` (src/MultiChartsShim/EasyLanguage/ElRuntime.cs; it keeps its values from bar to bar, `A[i][1]` reads
  element i - its index taken at the current bar - one bar back). A drawing call used for its id (`TL_ID = TL_New(...)`) is 0: a backtest draws nothing. An input with a constant default is an `[Input]` property; an input whose default is a price
  expression (Close, (H + L) / 2) is a function of bars ago.
- An expression is translated for a bar offset, so an argument of a history function (Average, Highest, StdDev ...)
  is evaluated at the past bars it covers; a function call site with history of its own (XAverage, RSI, the file's
  functions) is read at that offset from its kept values.
- Orders: `Buy` / `SellShort` enter (against a position they reverse it), `Sell` / `BuyToCover` exit; `next bar at
  market` / `on open` are market orders of the next bar, `this bar on close` of the current bar's close, `at X stop` /
  `at X limit` priced orders of the next bar. An exit without `from entry` exits the whole position (`Total`: the given
  size from it). The Set... stops become the shim's special orders.
- `Open next bar`, `Date next bar`, `Time next bar` make the strategy calculate at the open of the next bar.
- [DATA-SERIES] `Close of data2` reads the chart's second series; a function or an expression `of data2` is calculated on it.
  A variable of the study has no other series than data 1.
- [COMPANIONS] a function the file calls but does not hold comes from a text file of that name in <folder> (the functions
  of the author's repository), then from the language's standard functions (el_library.py). A function gets an input
  declared NumericRef by reference: it sets the caller's variable.
- A study the translator does not handle (a construct named in the error, as objects or arrays by reference) is reported
  with the construct and its line; nothing is approximated.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import el_library  # noqa: E402
from el_parse import ElError, one_study, split_units  # noqa: E402

PRICE = {"open": "Open", "o": "Open", "high": "High", "h": "High", "low": "Low", "l": "Low", "close": "Close",
         "c": "Close", "volume": "Volume", "v": "Volume", "ticks": "Ticks", "upticks": "UpTicks",
         "downticks": "DownTicks", "openint": "OpenInt", "oi": "OpenInt"}
SCALAR = {"absvalue": "AbsValue", "squareroot": "SquareRoot", "square": "Square", "power": "Power", "log": "Log",
          "expvalue": "ExpValue", "sine": "Sine", "cosine": "Cosine", "tangent": "Tangent",
          "arctangent": "ArcTangent", "round": "Round", "intportion": "IntPortion", "fracportion": "FracPortion",
          "mod": "Mod", "sign": "Sign", "neg": "Neg", "pos": "Pos", "ceiling": "Ceiling", "floor": "Floor",
          "minlist": "MinList", "maxlist": "MaxList", "minlist2": "MinList", "maxlist2": "MaxList"}
HISTORY = {"average": "Average", "averagefc": "Average", "summation": "Summation", "summationfc": "Summation",
           "highest": "Highest", "highestfc": "Highest", "lowest": "Lowest", "lowestfc": "Lowest",
           "highestbar": "HighestBar", "lowestbar": "LowestBar", "stddev": "StdDev", "standarddev": "StandardDev",
           "momentum": "Momentum", "rateofchange": "RateOfChange", "linearregvalue": "LinearRegValue",
           "waverage": "WAverage", "bollingerband": "BollingerBand",
           "linearregvaluefc": "LinearRegValue"}
# history functions of the shim that keep state of their own: (class, price property, length property)
STATEFUL = {"xaverage": ("XAverage", "Price", "Length"), "rsi": ("RSI", "price", "length")}
POSITION = {"marketposition": ("(double)this.MarketPosition({0})", "0"), "entryprice": ("this.EntryPrice({0})", "0"),
            "exitprice": ("this.ExitPrice({0})", "1"), "barssinceentry": ("(double)this.BarsSinceEntry({0})", "0"),
            "barssinceexit": ("(double)this.BarsSinceExit({0})", "1"),
            "positionprofit": ("this.PositionProfit({0})", "0"),
            "maxpositionprofit": ("this.MaxPositionProfit({0})", "0"),
            "maxpositionloss": ("this.MaxPositionLoss({0})", "0")}
POSITION0 = {"currentcontracts": "(double)Math.Abs(StrategyInfo.MarketPosition)",
             "currentshares": "(double)Math.Abs(StrategyInfo.MarketPosition)",
             "openpositionprofit": "this.OpenPositionProfit()", "netprofit": "StrategyInfo.NetProfit",
             "grossprofit": "StrategyInfo.GrossProfit", "grossloss": "StrategyInfo.GrossLoss",
             "totaltrades": "(double)StrategyInfo.TotalTrades", "avgentryprice": "StrategyInfo.AvgEntryPrice",
             "i_marketposition": "(double)StrategyInfo.MarketPosition", "i_avgentryprice": "StrategyInfo.AvgEntryPrice",
             "i_currentcontracts": "(double)Math.Abs(StrategyInfo.MarketPosition)", "i_currentshares": "(double)Math.Abs(StrategyInfo.MarketPosition)",
             "contractprofit": "El.PerContract(this.OpenPositionProfit(), StrategyInfo.MarketPosition)",
             "openentrymaxprofit": "this.MaxPositionProfit(0)", "openentryprofit": "this.OpenPositionProfit()",
             "numwintrades": "(double)StrategyInfo.NumWinTrades", "numlostrades": "(double)StrategyInfo.NumLossTrades",
             "i_openequity": "StrategyInfo.OpenEquity", "i_closedequity": "StrategyInfo.ClosedEquity"}
# the position's times, and the profit of an entry (a position of one entry: the settings do not add to it)
POSITION.update({"entrydate": ("El.Date(this.EntryTime({0}))", "0"), "entrytime": ("El.Time(this.EntryTime({0}))", "0"),
                 "exitdate": ("El.Date(this.ExitTime({0}))", "1"), "exittime": ("El.Time(this.ExitTime({0}))", "1"),
                 "maxcontracts": ("(double)Math.Abs(this.MarketPosition({0}))", "0")})
# functions of numbers and texts: (C# in El, result, arguments)
PLAIN = {"dayofweek": ("DayOfWeek", "num", "n"), "dayofmonth": ("DayOfMonth", "num", "n"), "month": ("Month", "num", "n"),
         "year": ("Year", "num", "n"), "eldate": ("ElDate", "num", "nnn"), "eldatetostring": ("ElDateToString", "str", "n"),
         "datetojulian": ("DateToJulian", "num", "n"), "juliantodate": ("JulianToDate", "num", "n"),
         "timetominutes": ("TimeToMinutes", "num", "n"), "minutestotime": ("MinutesToTime", "num", "n"),
         "calctime": ("CalcTime", "num", "nn"), "calcdate": ("CalcDate", "num", "nn"), "leftstr": ("LeftStr", "str", "sn"),
         "rightstr": ("RightStr", "str", "sn"), "midstr": ("MidStr", "str", "snn"), "instr": ("InStr", "num", "ss"),
         "strlen": ("StrLen", "num", "s"), "strtonum": ("StrToNum", "num", "s"), "upperstr": ("UpperStr", "str", "s"),
         "lowerstr": ("LowerStr", "str", "s")}
SPECIAL = {"setstoploss": "GenerateStopLoss", "setprofittarget": "GenerateProfitTarget",
           "setbreakeven": "GenerateBreakEven", "setdollartrailing": "GenerateDollarTrailing",
           "setpercenttrailing": "GeneratePercentTrailing"}
NOOP = re.compile(r"^(plot\d+|noplot|setplotcolor|setplotwidth|setplottype|alert|commentary\w*|text_\w+|tl_\w+|"
                  r"arw_\w+|fileappend|filedelete|clearprintlog|cleardebug|plotpb|plotpaintbar|setplotbgcolor)$")
DRAW_ID = re.compile(r"^(tl|text|arw)_(new|new_s|new_bn|new_dt|new_self|delete|set\w*)$")
CS_KEYWORDS = {"abstract", "as", "base", "bool", "break", "byte", "case", "catch", "char", "checked", "class",
               "const", "continue", "decimal", "default", "delegate", "do", "double", "else", "enum", "event",
               "explicit", "extern", "false", "finally", "fixed", "float", "for", "foreach", "goto", "if",
               "implicit", "in", "int", "interface", "internal", "is", "lock", "long", "namespace", "new", "null",
               "object", "operator", "out", "override", "params", "private", "protected", "public", "readonly",
               "ref", "return", "sbyte", "sealed", "short", "sizeof", "stackalloc", "static", "string", "struct",
               "switch", "this", "throw", "true", "try", "typeof", "uint", "ulong", "unchecked", "unsafe", "ushort",
               "using", "virtual", "void", "volatile", "while"}
BASE_MEMBERS = {"bars", "name", "output", "environment", "execinfo", "strategyinfo", "currentposition", "positions",
                "ordercreator", "maxbarsback", "positionside", "info", "value", "create", "startcalc", "calcbar",
                "destroy", "drwtext", "drwtrendline", "drwarrow", "drwrectangle", "barsofdata", "cursspecordersmode",
                "curspecordersmode", "plots", "alerts", "mcengine", "mcbarindex", "equals", "gethashcode", "tostring",
                "gettype"}
CS_TYPE = {"num": "double", "bool": "bool", "str": "string"}
# colour names as RGB numbers (red + 256 * green + 65536 * blue): inputs of plots, no part of a trading decision
COLORS = {"black": 0, "white": 16777215, "red": 255, "green": 65280, "blue": 16711680, "yellow": 65535,
          "cyan": 16776960, "magenta": 16711935, "darkgray": 8421504, "lightgray": 12632256, "darkred": 128,
          "darkgreen": 32768, "darkblue": 8388608, "darkcyan": 8421376, "darkmagenta": 8388736,
          "darkyellow": 32896, "darkbrown": 16512}


def ident(name: str) -> str:
    s = re.sub(r"\W", "_", name)
    return "_" + s if not s or s[0].isdigit() else s


def cs_num(v: float) -> str:
    if v == int(v) and abs(v) < 1e15:
        return f"{int(v)}.0"
    return repr(v)


def add_off(k: str, off: str) -> str:
    if off == "0":
        return k
    if k == "0":
        return off
    return f"{k} + {off}"


def walk(stmts):
    for s in stmts:
        yield s
        kind = s[0]
        if kind == "block":
            yield from walk(s[1])
        elif kind == "if":
            yield from walk([s[2]] + ([s[3]] if s[3] is not None else []))
        elif kind in ("for",):
            yield from walk([s[5]])
        elif kind == "while":
            yield from walk([s[2]])
        elif kind == "repeat":
            yield from walk(s[1])
        elif kind == "once":
            yield from walk([s[2]])
        elif kind == "switch":
            yield from walk([b for _, b in s[2]] + ([s[3]] if s[3] is not None else []))


def calls_in(node, out: set):
    if isinstance(node, tuple):
        if node and node[0] == "call":
            out.add(node[1])
        elif node and node[0] == "callstmt":
            out.add(node[1])
        elif node and node[0] == "name":
            out.add(node[1])
        for x in node[1:]:
            calls_in(x, out)
    elif isinstance(node, list):
        for x in node:
            calls_in(x, out)
    elif isinstance(node, dict):
        for x in node.values():
            calls_in(x, out)


class Sym:
    __slots__ = ("kind", "cs", "type", "dims")

    def __init__(self, kind, cs, type_, dims=0):
        self.kind, self.cs, self.type, self.dims = kind, cs, type_, dims


class Gen:
    """translates one study (strategy or function) into C# class text"""

    def __init__(self, unit: dict, functions: dict, kind: str, cls: str, fname: str | None = None):
        self.unit, self.functions, self.kind, self.cls, self.fname = unit, functions, kind, cls, fname
        self.syms: dict[str, Sym] = {}
        self.fields: list[str] = []
        self.ctor: list[str] = []
        self.create: list[str] = []
        self.start: list[str] = []
        self.n_call = self.n_order = self.n_lambda = self.n_tmp = 0
        self.loop_depth = 0
        self.uses_next_bar = False
        self.used_functions: set[str] = set()
        self.ret_type = None
        self.series: dict[str, str | None] = {}   # the data series a variable is declared for
        self.data = None              # [DATA-SERIES] the C# number of the series an expression is evaluated on, None = data 1
        self.entry_names: dict[str, list[str]] = {}
        self.order_fields: dict[int, str] = {}

    # ------------------------------------------------------------------------------------------ declarations
    def declare(self):
        for d in self.unit["decls"]:
            low, kind = d["name"], d["kind"]
            if low in self.syms:
                raise ElError(f"line {d['line']}: {d['orig']} declared twice")
            if kind == "input":
                self.declare_input(d)
            elif kind == "array":
                self.declare_array(d)
            elif kind == "const":
                code, t = self.tx(d["init"], "0")
                cs = "k_" + ident(low)
                self.fields.append(f"private const {CS_TYPE[t]} {cs} = {code};")
                self.syms[low] = Sym("const", cs, t)
            else:
                init = d["init"] if d["init"] is not None else ("num", 0.0)
                code, t = self.tx(init, "0")
                cs = "v_" + ident(low)
                if not self.is_constant(init):
                    # [INITIAL-VALUE] Alpha(2 / (Length + 1)), First(Close): the value at the study's first bar
                    self.start.append(f"{cs}.DefaultValue = {code};")
                    code = {"num": "0.0", "bool": "false", "str": "string.Empty"}[t]
                self.fields.append(f"private VariableSeries<{CS_TYPE[t]}> {cs};")
                more = f", {d['data']}" if d.get("data") and d["data"] > 1 else ""
                self.create.append(f"{cs} = new VariableSeries<{CS_TYPE[t]}>(this, {code}{more});")
                self.syms[low] = Sym("var", cs, t)
                self.series[low] = str(d["data"]) if more else None

    def const_type(self, e, d) -> str:
        if not self.is_constant(e):
            raise ElError(f"line {d['line']}: initial value of {d['orig']} is not a constant")
        return self.tx(e, "0")[1]

    def is_constant(self, e) -> bool:
        if e[0] in ("num", "str", "bool"):
            return True
        if e[0] == "un":
            return self.is_constant(e[2])
        if e[0] == "bin":
            return self.is_constant(e[2]) and self.is_constant(e[3])
        if e[0] == "name":
            s = self.syms.get(e[1])
            return s is not None and s.kind in ("const", "input")
        return False

    def declare_input(self, d):
        low, mods = d["name"], d["mods"]
        if self.kind == "function":
            ref = [m for m in mods if m.endswith("arrayref") or m.endswith("array")]
            if ref:
                raise ElError(f"line {d['line']}: function input {d['orig']}({ref[0]})")
            if any(m.endswith("ref") for m in mods):
                t = "bool" if any(m.startswith("truefalse") for m in mods) else "str" if any(m.startswith("string") for m in mods) else "num"
                cs = "p_" + ident(low)
                self.fields += [f"public Func<{CS_TYPE[t]}> {cs};", f"public Action<{CS_TYPE[t]}> {cs}_set;"]
                self.syms[low] = Sym("inref", cs, t)
                return
            t = "bool" if any(m.startswith("truefalse") for m in mods) else \
                "str" if any(m.startswith("string") for m in mods) else "num"
            series = any(m.endswith("series") for m in mods)
            cs = "p_" + ident(low)
            if series:
                self.fields.append(f"public Func<int, {CS_TYPE[t]}> {cs};")
                self.syms[low] = Sym("inseries", cs, t)
            else:
                self.fields.append(f"public Func<{CS_TYPE[t]}> {cs};")
                self.syms[low] = Sym("insimple", cs, t)
            return
        init = d["init"]
        if init is None:
            raise ElError(f"line {d['line']}: input {d['orig']} without a default")
        cs = ident(d["orig"])
        if cs.lower() in CS_KEYWORDS or cs.lower() in BASE_MEMBERS or cs.lower() in PRICE:
            cs = "in_" + cs
        if self.is_constant(init):
            code, t = self.tx(init, "0")
            self.fields.append(f"[Input] public {CS_TYPE[t]} {cs} {{ get; set; }}")
            self.ctor.append(f"{cs} = {code};")
            self.syms[low] = Sym("input", cs, t)
        else:
            # [SERIES-INPUT] a default like Close or (H + L) / 2: the input is that expression, read bars back
            self.syms[low] = Sym("inseries", "s_" + ident(low), "num")
            code, t = self.tx(init, "__b")
            self.syms[low].type = t
            self.fields.append(f"private Func<int, {CS_TYPE[t]}> s_{ident(low)};")
            self.start.append(f"s_{ident(low)} = __b => {code};")

    def declare_array(self, d):
        low = d["name"]
        if not d["dims"]:
            raise ElError(f"line {d['line']}: dynamic array {d['orig']}")
        init = d["init"] if d["init"] is not None else ("num", 0.0)
        t = self.const_type(init, d)
        code, _ = self.tx(init, "0")
        # an array declared [N] holds the elements 0 .. N
        dims = [f"El.I({self.tx(x, '0')[0]}) + 1" for x in d["dims"]]
        cs = "a_" + ident(low)
        self.fields.append(f"private ElArray<{CS_TYPE[t]}> {cs};")
        self.start.append(f"{cs} = new ElArray<{CS_TYPE[t]}>(this, {code}, {', '.join(dims)});")
        self.syms[low] = Sym("array", cs, t, len(dims))

    def auto_symbol(self, low: str):
        m = re.fullmatch(r"(value|condition)(\d{1,2})", low)
        if not m:
            return None
        t = "num" if m.group(1) == "value" else "bool"
        cs = "v_" + low
        self.fields.append(f"private VariableSeries<{CS_TYPE[t]}> {cs};")
        self.create.append(f"{cs} = new VariableSeries<{CS_TYPE[t]}>(this, {'0.0' if t == 'num' else 'false'});")
        sym = Sym("var", cs, t)
        self.syms[low] = sym
        return sym

    # ------------------------------------------------------------------------------------------ expressions
    def new_lambda(self) -> str:
        self.n_lambda += 1
        return f"__b{self.n_lambda}"

    def tx_num(self, e, off) -> str:
        code, t = self.tx(e, off)
        if t != "num":
            raise ElError(f"a number expected, {t} found: {code}")
        return code

    def tx_bool(self, e, off) -> str:
        code, t = self.tx(e, off)
        if t != "bool":
            raise ElError(f"a condition expected, {t} found: {code}")
        return code

    def tx_index(self, e, off) -> str:
        if e[0] == "num" and e[1] == int(e[1]):
            return str(int(e[1]))
        return f"El.I({self.tx_num(e, off)})"

    def tx(self, e, off: str):
        k = e[0]
        if k == "num":
            return cs_num(e[1]), "num"
        if k == "str":
            return '"' + e[1].replace("\\", "\\\\").replace('"', '\\"') + '"', "str"
        if k == "bool":
            return ("true" if e[1] else "false"), "bool"
        if k == "name":
            return self.tx_name(e[1], e[2], off)
        if k == "index":
            return self.tx_indexed(e, off)
        if k == "call":
            return self.tx_call(e, off)
        if k == "un":
            if e[1] == "-":
                return f"(-{self.tx_num(e[2], off)})", "num"
            return f"(!{self.tx_bool(e[2], off)})", "bool"
        if k == "bin":
            return self.tx_bin(e, off)
        if k == "cross":
            la, lb = self.new_lambda(), self.new_lambda()
            a = self.tx_num(e[2], add_off(la, off))
            b = self.tx_num(e[3], add_off(lb, off))
            fn = "CrossesOver" if e[1] == "over" else "CrossesUnder"
            return f"El.{fn}({la} => {a}, {lb} => {b}, ExecInfo.MaxBarsBack)", "bool"
        if k == "ofdata":
            before = self.data
            code, _ = self.tx(e[2], "0")
            self.data = None if e[2] == ("num", 1.0) else code[:-2] if e[2][0] == "num" else f"El.I({code})"
            try:
                return self.tx(e[1], off)
            finally:
                self.data = before
        if k == "nextbar":
            if off != "0":
                raise ElError(f"'{e[1]} next bar' read bars back")
            self.uses_next_bar = True
            if e[1] == "open":
                return "Bars.OpenNextBar()", "num"
            return f"El.{'Date' if e[1] == 'date' else 'Time'}(Bars.TimeNextBar())", "num"
        raise ElError(f"expression {k}")

    def tx_bin(self, e, off):
        op = e[1]
        a, ta = self.tx(e[2], off)
        b, tb = self.tx(e[3], off)
        if op in ("and", "or"):
            if ta != "bool" or tb != "bool":
                raise ElError(f"'{op}' of {ta} and {tb}")
            return f"({a} {'&&' if op == 'and' else '||'} {b})", "bool"
        if op in ("=", "<>", "<", ">", "<=", ">="):
            if ta != tb:
                raise ElError(f"comparison of {ta} and {tb}")
            if ta != "num" and op not in ("=", "<>"):
                raise ElError(f"'{op}' of {ta}")
            cs = {"=": "==", "<>": "!="}.get(op, op)
            if ta == "str":
                return f"({'' if op == '=' else '!'}string.Equals({a}, {b}, StringComparison.OrdinalIgnoreCase))", "bool"
            return f"({a} {cs} {b})", "bool"
        if op == "+" and (ta == "str" or tb == "str"):
            return f"({a} + {b})", "str"
        if ta != "num" or tb != "num":
            raise ElError(f"'{op}' of {ta} and {tb}")
        if op == "/":
            return f"El.Div({a}, {b})", "num"
        return f"({a} {op} {b})", "num"

    def bars(self) -> str:
        return "Bars" if self.data is None else f"BarsOfData({self.data})"

    def tx_name(self, low, orig, off):
        s = self.syms.get(low) or self.auto_symbol(low)
        if s is not None and self.data is not None and s.kind in ("var", "array", "ret", "inseries") and off != "0" \
                and self.series.get(low) != self.data:
            raise ElError(f"{orig}, a series of data 1, read bars back of another data series")
        if s is not None:
            if s.kind == "var":
                return (f"{s.cs}.Value" if off == "0" else f"{s.cs}[{off}]"), s.type
            if s.kind in ("input", "const"):
                return s.cs, s.type
            if s.kind == "inseries":
                return f"{s.cs}({off})", s.type
            if s.kind == "insimple" or s.kind == "inref" and off == "0":
                return f"{s.cs}()", s.type
            if s.kind == "inref":
                raise ElError(f"{orig}, an input by reference, read bars back")
            if s.kind == "array":
                raise ElError(f"array {orig} without an index")
            if s.kind == "ret":
                return (f"__ret.Value" if off == "0" else f"__ret[{off}]"), s.type
        bars = self.bars()
        if low in PRICE:
            return f"{bars}.{PRICE[low]}[{off}]", "num"
        if low in ("medianprice", "medprice"):
            return f"(({bars}.High[{off}] + {bars}.Low[{off}]) / 2)", "num"
        if low == "typicalprice":
            return f"(({bars}.High[{off}] + {bars}.Low[{off}] + {bars}.Close[{off}]) / 3)", "num"
        if low == "avgprice":
            return f"(({bars}.Open[{off}] + {bars}.High[{off}] + {bars}.Low[{off}] + {bars}.Close[{off}]) / 4)", "num"
        if low == "range":
            return f"({bars}.High[{off}] - {bars}.Low[{off}])", "num"
        if low in ("newline", "spaces"):
            return '" "', "str"
        if low in ("getsymbolname", "symbolname", "getstrategyname", "symbol"):
            return f"{bars}.Info.Name" if "symbol" in low else f'"{self.cls}"', "str"
        if low == "barinterval":
            return f"El.BarInterval({bars})", "num"
        if low == "bartype":
            return f"El.BarType({bars})", "num"
        if low.startswith("ai") and low in APPINFO:
            return "0.0", "num"
        if low in COLORS:
            return cs_num(COLORS[low]), "num"
        if low in ("date", "d"):
            return f"El.Date({bars}.Time[{off}])", "num"
        if low in ("time", "t"):
            return f"El.Time({bars}.Time[{off}])", "num"
        if low in ("currentbar", "barnumber"):
            return (f"(double){bars}.CurrentBar" if off == "0" else f"(double)({bars}.CurrentBar - ({off}))"), "num"
        if low == "maxbarsback":
            return "(double)ExecInfo.MaxBarsBack", "num"
        if low in ("sess1starttime", "sess1endtime", "sessionstarttime", "sessionendtime"):
            return f"El.Session({bars}, {'true' if 'start' in low else 'false'})", "num"
        if low == "lastbaronchart":
            return "Bars.LastBarOnChart", "bool"
        if low in ("bigpointvalue",):
            return "Bars.Info.BigPointValue", "num"
        if low in ("pointvalue",):
            return "(Bars.Info.BigPointValue / Bars.Info.PriceScale)", "num"
        if low in ("minmove",):
            return "Bars.Info.MinMove", "num"
        if low in ("pricescale",):
            return "Bars.Info.PriceScale", "num"
        if low in POSITION or low in POSITION0 or low in self.functions or low in ("truerange", "truehigh", "truelow", "barstatus"):
            return self.tx_call(("call", low, orig, []), off)
        raise ElError(f"unknown name {orig}")

    def tx_indexed(self, e, off):
        base, idx = e[1], e[2]
        if base[0] == "name":
            s = self.syms.get(base[1]) or self.auto_symbol(base[1])
            if s is not None and s.kind == "array":
                if len(idx) != s.dims:
                    raise ElError(f"array {base[2]} with {len(idx)} indexes")
                # [ARRAY-INDEX] the index is a position, evaluated at the current bar; a bar offset reads the
                # element's history (A[i][1] = element i one bar ago, i of this bar)
                index = ", ".join(self.tx_index(x, "0") for x in idx)
                if off == "0":
                    return f"{s.cs}[{index}]", s.type
                return f"{s.cs}.Ago({off}, {index})", s.type
        if len(idx) != 1:
            raise ElError("bars back with several indexes")
        k = self.tx_index(idx[0], off)
        return self.tx(base, add_off(k, off))

    def call_site(self, cls: str) -> str:
        if self.loop_depth > 0:
            raise ElError(f"function {cls} with a history of its own called inside a loop")
        self.n_call += 1
        f = f"f{self.n_call}"
        self.fields.append(f"private {cls} {f};")
        self.create.append(f"{f} = new {cls}(this{'' if self.data is None else ', ' + self.data});")
        return f

    def constant_code(self, e, what: str) -> str:
        """an argument the shim's function takes once per run (a length): inputs, constants, literals"""
        names = set()
        calls_in(e, names)
        for n in names:
            s = self.syms.get(n)
            if s is None or s.kind not in ("input", "const", "insimple"):
                raise ElError(f"{what} that changes during the run")
        return self.tx_num(e, "0")

    def tx_call(self, e, off):
        low, orig, args = e[1], e[2], e[3]
        if low in self.functions:
            return self.tx_user_call(low, orig, args, off)
        if low in SCALAR:
            return f"El.{SCALAR[low]}({', '.join(self.tx_num(a, off) for a in args)})", "num"
        if low in ("iff", "ifflogic"):
            if len(args) != 3:
                raise ElError(f"{orig} with {len(args)} arguments")
            c = self.tx_bool(args[0], off)
            a, ta = self.tx(args[1], off)
            b, tb = self.tx(args[2], off)
            if ta != tb:
                raise ElError(f"{orig} of {ta} and {tb}")
            return f"({c} ? {a} : {b})", ta
        if low in HISTORY:
            if not args:
                raise ElError(f"{orig} without arguments")
            lam = self.new_lambda()
            price = self.tx_num(args[0], add_off(lam, off))
            rest = [self.tx_num(a, off) for a in args[1:]]
            return f"El.{HISTORY[low]}({lam} => {price}{''.join(', ' + r for r in rest)})", "num"
        if low in STATEFUL:
            cls, p_price, p_len = STATEFUL[low]
            if len(args) != 2:
                raise ElError(f"{orig} with {len(args)} arguments")
            f = self.call_site(f"PowerLanguage.Function.{cls}")
            lam = self.new_lambda()
            self.start.append(f"{f}.{p_price} = new SeriesExpression<double>({lam} => {self.tx_num(args[0], lam)});")
            self.start.append(f"{f}.{p_len} = El.I({self.constant_code(args[1], orig + ' length')});")
            return f"{f}[{off}]", "num"
        bars = self.bars()
        if low == "truerange":
            return f"El.TrueRange({bars}, {off})", "num"
        if low in ("truehigh", "truelow"):
            return f"El.{'TrueHigh' if low == 'truehigh' else 'TrueLow'}({bars}, {off})", "num"
        if low in ("avgtruerange", "averagetruerange"):
            return f"El.AvgTrueRange({bars}, {self.tx_num(args[0], off)}, {off})", "num"
        if low == "cci":
            return f"El.CCI({bars}, {self.tx_num(args[0], off)}, {off})", "num"
        if low in PLAIN:
            fn, t, want = PLAIN[low]
            if len(args) != len(want):
                raise ElError(f"{orig} with {len(args)} arguments")
            given = [self.tx(a, off) for a in args]
            for (code, ta), w in zip(given, want):
                if ta != {"n": "num", "s": "str"}[w]:
                    raise ElError(f"{orig} of {ta}")
            return f"El.{fn}({', '.join(code for code, _ in given)})", t
        if low == "iffstring":
            return self.tx_call(("call", "iff", orig, args), off)
        if low == "spaces":
            return f"new string(' ', El.I({self.tx_num(args[0], off)}))", "str"
        if low == "barstatus":
            # [BAR-STATUS] 2 = the bar has closed, 1 = inside it, 0 = its open; -1 a series the chart does not have
            return f"El.BarStatus(this, {self.tx_index(args[0], off) if args else self.data or 1})", "num"
        if low == "getappinfo":
            return "0.0", "num"       # [APP-INFO] no optimization, no portfolio, no real-time chart
        if low in POSITION or low in POSITION0:
            if off != "0":
                raise ElError(f"{orig} read bars back")
            if low in POSITION0:
                return POSITION0[low], "num"
            fmt, default = POSITION[low]
            n = self.tx_index(args[0], off) if args else default
            return fmt.format(n), "num"
        if low == "numtostr":
            return f"El.NumToStr({', '.join(self.tx_num(a, off) for a in args)})", "str"
        if low == "bardatetime.tostring" and not args:
            # [BARDATETIME-TEXT] the bar's date and time as text (a Print argument)
            return f"El.DateTimeText(Bars.Time[{off}])", "str"
        if DRAW_ID.match(low):
            # [DRAWING-ID] a drawing call used for its id (TL_ID = TL_New(...)): a backtest draws nothing; the id
            # only goes back into drawing calls
            return "0.0", "num"
        raise ElError(f"function {orig}")

    def tx_user_call(self, low, orig, args, off):
        fu = self.functions[low]
        params = fu["params"]
        if fu["cls"] == self.cls:
            raise ElError(f"function {orig} calls itself")
        if len(args) != len(params):
            raise ElError(f"{orig} with {len(args)} arguments, it has {len(params)} inputs")
        self.used_functions.add(low)
        f = self.call_site(fu["cls"])
        for (pname, pkind, ptype), a in zip(params, args):
            if pkind == "inseries":
                lam = self.new_lambda()
                code, t = self.tx(a, lam)
                self.start.append(f"{f}.{pname} = {lam} => {code};")
            elif pkind == "inref":
                v = (self.syms.get(a[1]) or self.auto_symbol(a[1])) if a[0] == "name" else None
                if v is None or v.kind not in ("var", "inref"):
                    raise ElError(f"{orig}: input {pname[2:]} is set by the function, no variable given")
                t = v.type
                get, put = (f"{v.cs}.Value", f"{v.cs}.Value = __x") if v.kind == "var" else (f"{v.cs}()", f"{v.cs}_set(__x)")
                self.start += [f"{f}.{pname} = () => {get};", f"{f}.{pname}_set = __x => {put};"]
            else:
                code, t = self.tx(a, "0")
                self.start.append(f"{f}.{pname} = () => {code};")
            if t != ptype:
                raise ElError(f"{orig}: input {pname[2:]} is {ptype}, {t} given")
        return f"{f}[{off}]", fu["type"]

    # ------------------------------------------------------------------------------------------ statements
    def stmts(self, stmts, ind) -> list[str]:
        out = []
        for s in stmts:
            out.extend(self.stmt(s, ind))
        return out

    def stmt(self, s, ind) -> list[str]:
        p = "   " * ind
        k = s[0]
        if k == "empty":
            return []
        if k == "block":
            return self.stmts(s[1], ind)
        if k == "assign":
            return [p + self.assign(s[1], s[2])]
        if k == "if":
            out = [p + f"if ({self.tx_bool(s[1], '0')})", p + "{"] + self.stmt(s[2], ind + 1) + [p + "}"]
            if s[3] is not None:
                out += [p + "else", p + "{"] + self.stmt(s[3], ind + 1) + [p + "}"]
            return out
        if k == "for":
            var = self.syms.get(s[1]) or self.auto_symbol(s[1])
            if var is None or var.kind != "var" or var.type != "num":
                raise ElError(f"loop variable {s[1]}")
            self.n_tmp += 1
            end = f"__end{self.n_tmp}"
            start = self.tx_num(s[2], "0")
            stop = self.tx_num(s[3], "0")
            cmp, step = ("<=", "+= 1") if s[4] > 0 else (">=", "-= 1")
            self.loop_depth += 1
            body = self.stmt(s[5], ind + 1)
            self.loop_depth -= 1
            return [p + f"var {end} = {stop};",
                    p + f"for ({var.cs}.Value = {start}; {var.cs}.Value {cmp} {end}; {var.cs}.Value {step})",
                    p + "{"] + body + [p + "}"]
        if k == "while":
            self.loop_depth += 1
            body = self.stmt(s[2], ind + 1)
            self.loop_depth -= 1
            return [p + f"while ({self.tx_bool(s[1], '0')})", p + "{"] + body + [p + "}"]
        if k == "repeat":
            self.loop_depth += 1
            body = self.stmts(s[1], ind + 1)
            self.loop_depth -= 1
            return [p + "do", p + "{"] + body + [p + f"}} while (!{self.tx_bool(s[2], '0')});"]
        if k == "once":
            self.n_tmp += 1
            flag = f"__once{self.n_tmp}"
            self.fields.append(f"private bool {flag};")
            cond = f" && {self.tx_bool(s[1], '0')}" if s[1] is not None else ""
            return [p + f"if (!{flag}{cond})", p + "{", p + f"   {flag} = true;"] + self.stmt(s[2], ind + 1) + [p + "}"]
        if k == "switch":
            return self.switch(s, ind)
        if k == "order":
            return [p + x for x in self.order(s)]
        if k == "callstmt" and s[1] in ("break", "continue") and not s[3]:
            if not self.loop_depth:
                raise ElError(f"{s[2]} outside a loop")
            return [p + s[1] + ";"]
        if k == "callstmt":
            return [p + x for x in self.call_stmt(s)]
        if k == "throw":
            # [THROW] the run stops with the study's message, as the platform stops the study
            e = s[1]
            if e[0] != "call" or e[1] != "exception.create" or len(e[3]) != 1:
                raise ElError("throw of another object than Exception.Create(message)")
            code, t = self.tx(e[3][0], "0")
            if t != "str":
                code = f"El.NumToStr({code}, 2)" if t == "num" else f"({code}).ToString()"
            return [p + f"throw new ElRuntimeException({code});"]
        raise ElError(f"statement {k}")

    def switch(self, s, ind):
        p = "   " * ind
        self.n_tmp += 1
        v = f"__sw{self.n_tmp}"
        code, t = self.tx(s[1], "0")
        out = [p + "{", p + f"   var {v} = {code};"]
        first = True
        for labels, body in s[2]:
            conds = []
            for lab in labels:
                if lab[0] == "range":
                    conds.append(f"({v} >= {self.tx_num(lab[1], '0')} && {v} <= {self.tx_num(lab[2], '0')})")
                else:
                    c, tc = self.tx(lab[1], "0")
                    conds.append(f"({v} == {c})" if tc != "str" else
                                 f"string.Equals({v}, {c}, StringComparison.OrdinalIgnoreCase)")
            out += [p + f"   {'if' if first else 'else if'} ({' || '.join(conds)})", p + "   {"]
            out += self.stmt(body, ind + 2) + [p + "   }"]
            first = False
        if s[3] is not None:
            if first:
                out += self.stmt(s[3], ind + 1)
            else:
                out += [p + "   else", p + "   {"] + self.stmt(s[3], ind + 2) + [p + "   }"]
        return out + [p + "}"]

    def assign(self, target, value) -> str:
        if target[0] == "name":
            low = target[1]
            if self.kind == "function" and low == self.fname:
                code, t = self.tx(value, "0")
                if self.ret_type is None:
                    self.ret_type = t
                elif self.ret_type != t:
                    raise ElError(f"function {target[2]} returns {self.ret_type} and {t}")
                return f"__ret.Value = {code};"
            s = self.syms.get(low) or self.auto_symbol(low)
            if s is None:
                raise ElError(f"assignment to unknown name {target[2]}")
            if s.kind not in ("var", "inref"):
                raise ElError(f"assignment to {s.kind} {target[2]}")
            code, t = self.tx(value, "0")
            if t != s.type:
                raise ElError(f"{t} assigned to {s.type} variable {target[2]}")
            return f"{s.cs}_set({code});" if s.kind == "inref" else f"{s.cs}.Value = {code};"
        if target[0] == "index" and target[1][0] == "name":
            s = self.syms.get(target[1][1])
            if s is not None and s.kind == "array":
                code, t = self.tx(value, "0")
                if t != s.type:
                    raise ElError(f"{t} assigned to {s.type} array {target[1][2]}")
                lhs, _ = self.tx(target, "0")
                return f"{lhs} = {code};"
            raise ElError(f"assignment to {target[1][2]} bars back")
        raise ElError("assignment target")

    def call_stmt(self, s) -> list[str]:
        low, orig, args = s[1], s[2], s[3]
        if NOOP.match(low):
            return [f"// {orig}: not shown in a backtest"]
        if low == "print":
            # [PRINT-TARGET] Print(File("c:/x.csv"), ...), Print(Printer, ...): the text goes to the log
            parts = [self.tx(a, "0")[0] for a in args if a[1] not in ("file", "printer")]
            return [f"Output.WriteLine(\"{{0}}\", string.Join(\" \", new object[] {{ {', '.join(parts)} }}));"]
        if low == "raiseruntimeerror":
            return [f"throw new ElRuntimeException({self.tx(args[0], '0')[0]});"]
        if low in SPECIAL:
            if self.kind != "strategy":
                raise ElError(f"{orig} in a function")
            return [f"{SPECIAL[low]}({', '.join(self.tx_num(a, '0') for a in args)});"]
        if low == "setexitonclose":
            return ["GenerateExitOnClose();"]
        if low in ("setstopshare", "setstopcontract"):
            return ["CurSpecOrdersMode = ESpecOrdersMode.PerContract;"]
        if low == "setstopposition":
            return ["CurSpecOrdersMode = ESpecOrdersMode.PerPosition;"]
        if low in self.functions:
            code, _ = self.tx_user_call(low, orig, args, "0")
            return [f"_ = {code};"]
        raise ElError(f"statement {orig}")

    # ------------------------------------------------------------------------------------------ orders
    def prepare_orders(self):
        """one order object per order statement; entries by name, for the exits `from entry`"""
        for s in walk(self.unit["stmts"]):
            if s[0] != "order":
                continue
            self.n_order += 1
            self.order_fields[id(s)] = f"o{self.n_order}"
            if s[1] in ("buy", "sellshort") and s[2] is not None:
                if s[2][0] == "str":
                    self.entry_names.setdefault(s[2][1].lower(), []).append(f"o{self.n_order}")

    def order(self, s) -> list[str]:
        _, verb, name, from_entry, qty, total, timing, kind, price, line = s
        if self.kind != "strategy":
            raise ElError(f"line {line}: order in a function")
        f = self.order_fields[id(s)]
        action = {"buy": "Buy", "sellshort": "SellShort", "sell": "Sell", "buytocover": "BuyToCover"}[verb]
        lots = "Contracts.UserSpecified" if qty is not None else "Contracts.Default"
        nm = ""
        if name is not None:
            code, t = self.tx(name, "0") if self.is_constant(name) else ("", "")
            if t != "str":
                raise ElError(f"line {line}: order name is not a constant text")
            nm = ", " + code
        exit_info = ""
        if verb in ("sell", "buytocover"):
            if from_entry is not None:
                if from_entry[0] != "str":
                    raise ElError(f"line {line}: entry name is not a text")
                entries = self.entry_names.get(from_entry[1].lower(), [])
                if len(entries) != 1:
                    raise ElError(f"line {line}: exit from entry '{from_entry[1]}' of {len(entries)} entry orders")
                exit_info = f", OrderExit.FromEntry({entries[0]})"
            else:
                exit_info = ", OrderExit.Total" if total else ", OrderExit.FromAll"
        params = f"new SOrderParameters({lots}{nm}, EOrderAction.{action}{exit_info})"
        creator = {"market": "MarketNextBar", "close": "MarketThisBar", "stop": "Stop", "limit": "Limit"}[kind]
        otype = "IOrderMarket" if kind in ("market", "close") else "IOrderPriced"
        self.fields.append(f"private {otype} {f};")
        self.create.append(f"{f} = OrderCreator.{creator}({params});")
        args = []
        if price is not None:
            args.append(self.tx_num(price, "0"))
        if qty is None:
            return [f"{f}.Send({', '.join(args)});"]
        self.n_tmp += 1
        q = f"__q{self.n_tmp}"
        args.append(q)
        if verb not in ("sell", "buytocover"):      # [SIZE-ZERO] the engine counts an entry with no contract
            return [f"{{ var {q} = Math.Max(0, El.I({self.tx_num(qty, '0')})); {f}.Send({', '.join(args)}); }}"]
        return [f"{{ var {q} = El.I({self.tx_num(qty, '0')}); if ({q} > 0) {f}.Send({', '.join(args)}); }}"]

    # ------------------------------------------------------------------------------------------ class text
    def build(self) -> str:
        rtype = result_type(self.unit, self.fname) if self.kind == "function" else "num"
        if self.kind == "function":
            self.syms[self.fname] = Sym("ret", "__ret", rtype)
        self.declare()
        if self.kind == "strategy":
            self.prepare_orders()
        body = self.stmts(self.unit["stmts"], 3)
        if self.kind == "function":
            t = self.ret_type or "num"
            if t != rtype:
                raise ElError(f"function returning {t}, not {rtype}")
            cs = CS_TYPE[t]
            self.fields.insert(0, f"private VariableSeries<{cs}> __ret;")
            self.create.insert(0, f"__ret = new VariableSeries<{cs}>(this, {({'num': '0.0', 'bool': 'false', 'str': 'string.Empty'})[t]});")
        attrs = []
        if self.kind == "strategy":
            iog = (self.unit.get("attrs") or {}).get("intrabarordergeneration") == "true"
            attrs.append(f"[IOGMode(IOGMode.{'Enabled' if iog else 'Disabled'})]")
            if self.uses_next_bar:
                attrs.append("[CalcAtOpenNextBar(true)]")
        base = "SignalObject" if self.kind == "strategy" else f"FunctionSeries<{CS_TYPE[rtype]}>"
        ctor_arg = "object ctx" if self.kind == "strategy" else "CStudyControl ctx"
        lines = [f"   {a}" for a in attrs]
        lines += [f"   public sealed class {self.cls} : {base}", "   {"]
        lines += [f"      {x}" for x in self.fields]
        lines += ["", f"      public {self.cls}({ctor_arg}) : base(ctx)", "      {"]
        lines += [f"         {x}" for x in self.ctor] + ["      }", ""]
        if self.kind == "function":
            lines += [f"      public {self.cls}(CStudyControl ctx, int data) : base(ctx, data) {{ }}", ""]
        lines += ["      protected override void Create()", "      {"] + [f"         {x}" for x in self.create]
        lines += ["      }", "", "      protected override void StartCalc()", "      {"]
        lines += [f"         {x}" for x in self.start] + ["      }", ""]
        if self.kind == "strategy":
            lines += ["      protected override void CalcBar()", "      {"] + body + ["      }"]
        else:
            lines += [f"      protected override {CS_TYPE[rtype]} CalcBar()", "      {"] + body
            lines += ["         return __ret.Value;", "      }"]
        lines.append("   }")
        return "\n".join(lines)


# ---------------------------------------------------------------------------------------------- file level

def unit_name(u: dict, i: int) -> str | None:
    h = u.get("header")
    return h[1] if h else None


def has_orders(u) -> bool:
    return any(s[0] == "order" for s in walk(u["stmts"]))


def returned_name(u: dict, label: str) -> str:
    """the name a function's body assigns its result to: the label, or - when the body never assigns the label -
    the one assigned name that is no declaration of the function"""
    declared = {d["name"] for d in u["decls"]}
    targets = {s[1][1] for s in walk(u["stmts"]) if s[0] == "assign" and s[1][0] == "name"} - declared
    targets = {t for t in targets if not re.fullmatch(r"(value|condition)\d{1,2}", t)}
    if label in targets or len(targets) != 1:
        return label
    return targets.pop()


def result_type(u: dict, name: str) -> str:
    """what the function's first result is: a number, a condition or a text"""
    decl = {d["name"]: d for d in u["decls"]}

    def of(e):
        if e[0] in ("bool", "cross") or e[0] == "un" and e[1] == "not" or e[0] == "bin" and e[1] in ("and", "or", "=", "<>", "<", ">", "<=", ">="):
            return "bool"
        if e[0] == "str" or e[0] == "bin" and e[1] == "+" and "str" in (of(e[2]), of(e[3])):
            return "str"
        if e[0] == "name" and re.fullmatch(r"condition\d{1,2}", e[1]):
            return "bool"
        if e[0] == "name" and e[1] in decl:
            d = decl[e[1]]
            if any(m.startswith("truefalse") for m in d["mods"]):
                return "bool"
            if any(m.startswith("string") for m in d["mods"]):
                return "str"
            return of(d["init"]) if d["init"] is not None and d["init"] != e else "num"
        return "num"
    for s in walk(u["stmts"]):
        if s[0] == "assign" and s[1][0] == "name" and s[1][1] == name:
            return of(s[2])
    return "num"


def function_signature(u: dict, low: str) -> dict:
    params = []
    for d in u["decls"]:
        if d["kind"] != "input":
            continue
        mods = d["mods"]
        t = "bool" if any(m.startswith("truefalse") for m in mods) else \
            "str" if any(m.startswith("string") for m in mods) else "num"
        kind = "inseries" if any(m.endswith("series") for m in mods) else \
            "inref" if any(m.endswith("ref") and not m.endswith("arrayref") for m in mods) else "insimple"
        params.append(("p_" + ident(d["name"]), kind, t))
    return {"unit": u, "params": params, "cls": "ElF_" + ident(low), "type": result_type(u, low), "name": low}


APPINFO = {"aioptimizing", "aistrategyauto", "airealtimecalc", "aiisportfoliomode", "aimacroenabled", "aistrategyautoconf",
           "aihighestdispvalue", "aispacetoright", "airunningopttype", "ailefttrimming", "aiapplicationtype"}


def plain_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def folder_functions(folder) -> dict[str, str]:
    """[COMPANIONS] {name without signs: text} of the function files of a folder (TSMMAsignal.txt holds TSM_MAsignal)"""
    out = {}
    if folder is not None and Path(folder).is_dir():
        for f in sorted(Path(folder).iterdir()):
            out.setdefault(plain_name(f.stem), f.read_text(encoding="utf-8-sig", errors="replace"))
    return out


def translate(text: str, companions: dict[str, str] | None = None) -> tuple[str, list[dict]]:
    units = split_units(text)
    cs, report = translate_units(units, companions)
    if any(r["kind"] == "strategy" and r["status"] == "error" for r in report) and len(one_study(units)) < len(units):
        whole = translate_units(one_study(split_units(text)), companions)     # [LATE-DECLARATIONS]
        if whole[0]:
            return whole
    return cs, report


def translate_units(units: list[dict], companions: dict[str, str] | None) -> tuple[str, list[dict]]:
    report = []
    functions: dict[str, dict] = {}
    for i, u in enumerate(units):
        h = u.get("header")
        if h and h[0] == "function":
            low = h[1].strip().lower()
            if not re.fullmatch(r"[a-z_$#][\w$#.]*", low):
                report.append({"unit": i, "kind": "function", "status": "error", "error": f"function name {h[1]!r}"})
                continue
            body_name = returned_name(u, low)
            if body_name != low:
                # [FUNCTION-NAME] the listing's label and the code disagree: the body returns through another name
                # and that is the name the code calls it by
                report.append({"unit": i, "kind": "function", "status": "note",
                               "note": f"label {h[1]!r}, the body returns as {body_name!r}"})
                low = body_name
            functions[low] = function_signature(u, low)
    standard = el_library.sources()

    def missing(u: dict) -> None:
        """[COMPANIONS] the functions the study names and the file does not hold"""
        names: set[str] = set()
        calls_in(u["decls"], names)
        calls_in(u["stmts"], names)
        own = {d["name"] for d in u["decls"]}
        for low in sorted(names):
            if low in own or low in functions or low in PRICE or low in SCALAR or low in HISTORY or low in STATEFUL or low in PLAIN:
                continue
            found = (companions or {}).get(plain_name(low)) or standard.get(el_library.SAME.get(low, low))
            if not found:
                continue
            try:
                part = [x for x in one_study(split_units(found)) if not has_orders(x) and x["stmts"]]
            except ElError as e:
                report.append({"unit": None, "kind": "function", "status": "note", "note": f"{low}: {e}"})
                continue
            if len(part) != 1:
                continue
            name = returned_name(part[0], el_library.SAME.get(low, low) if found == standard.get(el_library.SAME.get(low, low)) else low)
            known = next((f for f in functions.values() if f["name"] == name), None)
            functions[low] = known or function_signature(part[0], name)
            if known is None:
                missing(part[0])

    for u in units:
        if has_orders(u) or (u.get("header") or ("",))[0] == "function":
            missing(u)
    built: dict[str, tuple] = {}     # function -> (class text | None, error | None, functions it calls)

    def build_function(low: str):
        if low not in built and functions[low]["unit"].get("error"):
            built[low] = (None, functions[low]["unit"]["error"], set())   # [UNIT-RESYNC] it did not parse
        if low not in built:
            built[low] = (None, "recursive call", set())
            fu = functions[low]
            g = Gen(fu["unit"], functions, "function", fu["cls"], fname=fu["name"])
            try:
                built[low] = (g.build(), None, set(g.used_functions))
            except ElError as e:
                built[low] = (None, str(e), set(g.used_functions))
            for callee in built[low][2]:
                build_function(callee)
        return built[low]

    def closure(direct: set) -> set:
        seen, todo = set(), list(direct)
        while todo:
            low = todo.pop()
            if low not in seen:
                seen.add(low)
                todo.extend(build_function(low)[2])
        return seen

    classes, needed, names = [], set(), set()
    for i, u in enumerate(units):
        if u.get("error"):
            # [UNIT-RESYNC] a study that did not parse: an error where it is a strategy (by its header or the orders
            # before the error), otherwise left out with its error noted
            strategy = u["header"][0] in ("strategy", "signal") or has_orders(u)
            report.append({"unit": i, "kind": "strategy" if strategy else u["header"][0],
                           "class": "El_" + ident(unit_name(u, i)) if strategy else None,
                           "status": "error" if strategy else "skipped", "error": u["error"]})
            continue
        if not has_orders(u):
            continue
        raw = unit_name(u, i) or f"Strategy{i + 1}"
        cls = "El_" + ident(raw)
        while cls in names:
            cls += "_"
        names.add(cls)
        g = Gen(u, functions, "strategy", cls)
        try:
            text_cls = g.build()
        except ElError as e:
            report.append({"unit": i, "kind": "strategy", "class": cls, "status": "error", "error": str(e)})
            continue
        calls = closure(g.used_functions)
        bad = [(low, build_function(low)[1]) for low in sorted(calls) if build_function(low)[1]]
        if bad:
            report.append({"unit": i, "kind": "strategy", "class": cls, "status": "error",
                           "error": f"calls function {bad[0][0]}: {bad[0][1]}"})
            continue
        classes.append(text_cls)
        needed |= calls
        report.append({"unit": i, "kind": "strategy", "class": cls, "status": "ok", "functions": sorted(calls)})
    if not classes:
        return "", report
    fclasses = list({functions[low]["cls"]: built[low][0] for low in sorted(needed)}.values())
    head = ["// Translated from EasyLanguage by QuantroLean tools/EasyLanguage/el_translate.py.",
            "using System;", "using PowerLanguage;", "using PowerLanguage.Function;", "using QuantroLean.EasyLanguage;",
            "", "namespace PowerLanguage.Strategy", "{"]
    return "\n".join(head + ["\n\n".join(classes + fclasses), "}", ""]), report


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    text = src.read_text(encoding="utf-8-sig", errors="replace")
    try:
        cs, report = translate(text, folder_functions(sys.argv[3] if len(sys.argv) > 3 else None))
    except ElError as e:
        print(f"parse error: {e}")
        sys.exit(2)
    for r in report:
        print(r)
    if cs:
        out.write_text(cs, encoding="utf-8")
    sys.exit(0 if cs else 1)


if __name__ == "__main__":
    main()
