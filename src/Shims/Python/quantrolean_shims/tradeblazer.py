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
"""tradeblazer.py: strategies of TradeBlazer (China; Params ... Vars ... Begin ... End) made into Python and run on bars.

    units(text) -> [Unit]: the scripts of a file that send orders; Unit.error says why one is not run
    run(unit, build(unit), market) -> (UTC seconds, signed lots, prices, steps, closes) as formula_market.run gives them

What a script counts on is TradeBlazer's test of the past: it runs once per bar, a series takes over its value from bar to bar, an order is filled on the same
bar at the price it names. That price may be one the bar had left before the script could know. So:
- [MINUTES] The script runs every minute on the bar as far as it has come. Every run starts from the values the series had when the bar began, or after the last
  order on this bar.
- [AT-MARKET] An order is filled at the close of the minute that sent it, whatever price it names: that price may have passed before the script's other conditions
  held. One priced at the close of the bar waits for the bar's last minute. A line sends one order a bar.
- [ONE-UNIT] Buy while long adds only in a script that looks at the size of its position or its last entry. Buy while short closes the short position first.
- Lots are parts of the first order; clock and prices as in formula_market.py ([CHINESE-DAY], [LEVEL])."""
from __future__ import annotations

import math
import re

import numpy as np
from numba import njit

from . import formula_studies as S
from .formula import WIDE

nan = math.nan
ORDER = re.compile(r"(?i)\b(?:buy|sellshort)\s*\(")
BODY = re.compile(r"(?ims)^[ \t]*begin\b(.*?)^[ \t]*end\b(?!\s*(?:else|if))")
SCRIPT = re.compile(r"(?ims)(?:^[ \t]*params\b(?P<params>.*?))?^[ \t]*vars\b(?P<vars>.*?)^[ \t]*begin\b(?P<body>.*?)(?:^[ \t]*end\b|\Z)")
BARE = re.compile(r"(?ims)^[ \t]*params\b(?P<params>.*?)^[ \t]*begin\b(?P<body>.*?)(?:^[ \t]*end\b|\Z)")
DECLARED = re.compile(r"(?i)\b(numericseries|numericref|numeric|boolseries|boolref|bool|integer|stringseries|stringref|string)\s+([^;]+);")
TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d*)?(?:e[-+]?\d+)?|\.\d+)|(?P<name>[^\W\d]\w*(?:\.[^\W\d]\w*)?)|(?P<str>\"[^\"\n]*\")|(?P<op>==|!=|<>|>=|<=|&&|\|\||\+\+|--|\+=|-=|[-+*/^%<>=!;,(){}\[\]]))", re.I)
QUIET = re.compile(r"^(?:plot\w*|unplot\w*|commentary|alert\w*|fileappend|filedelete|print|setbarback|return_value|settbprofilestring|setinputs|playsound|a_deleteorder|emptyfile)$")
WORDS = {
    "open": "O[k]", "o": "O[k]", "high": "H[k]", "h": "H[k]", "low": "L[k]", "l": "L[k]", "close": "C[k]", "c": "C[k]", "vol": "V[k]", "v": "V[k]", "volume": "V[k]", "q_last": "C[k]", "q_askprice": "C[k]", "q_bidprice": "C[k]", "q_open": "S.dayago(D, Z, 0, 0)",
    "date": "(20000000 + T[0, k])", "truedate": "(20000000 + T[0, k])", "time": "T[1, k] / 1e4", "currenttime": "CLK[i]", "currentdate": "(20000000 + T[0, k])", "systemdatetime": "nan", "day": "T[4, k]", "month": "T[3, k]", "year": "T[2, k]",
    "weekday": "T[7, k]", "hour": "T[5, k]", "minute": "T[6, k]", "dayofweek": "T[7, k]", "currentbar": "float(k)", "barstatus": "(0.0 if k == 0 else 1.0)", "barssincetoday": "(T[8, k] - 1)", "minmove": "1.0", "pricescale": "TICK", "contractunit": "1.0", "bigpointvalue": "1.0",
    "marginratio": "0.1", "barinterval": "float(PER)", "bartype": "1.0", "a_currentequity": "1e6", "portfolio_currentequity": "1e6", "portfolio_currentcapital": "1e6", "portfolio_usedmargin": "0.0", "a_totalfreeze": "0.0", "currentcapital": "1e6", "portfolio_inititalcapital": "1e6",
    "initialcapital": "1e6", "a_freemargin": "1e6", "a_totalmargin": "0.0", "marketposition": "S.side(P)", "currentcontracts": "(P[0] + P[1])", "currententries": "P[25]", "entryprice": "P[22]", "avgentryprice": "(P[6] if P[0] > 0 else P[7])", "lastentryprice": "P[23]", "exitprice": "P[24]",
    "lastexitprice": "P[24]", "barssinceentry": "S.since(P[26], k)", "barssincelastentry": "S.since(P[27], k)", "barssinceexit": "S.since(P[28], k)", "contractprofit": "(C[k] - P[6] if P[0] > 0 else P[7] - C[k] if P[1] > 0 else 0.0)",
    "positionprofit": "(P[0] * (C[k] - P[6]) + P[1] * (P[7] - C[k]))", "a_buyavgprice": "P[6]", "a_sellavgprice": "P[7]", "a_buyposition": "P[0]", "a_sellposition": "P[1]", "a_todaybuyposition": "P[0]", "a_todaysellposition": "P[1]", "entrydate": "(20000000 + T[0, max(int(P[26]), 0)])",
    "lastentrydate": "(20000000 + T[0, max(int(P[27]), 0)])", "entrytime": "T[1, max(int(P[26]), 0)] / 1e4", "exitdate": "(20000000 + T[0, max(int(P[28]), 0)])", "exittime": "T[1, max(int(P[28]), 0)] / 1e4", "true": "1.0", "false": "0.0", "invalidnumeric": "nan", "invalidinteger": "nan",
    "truerange": "S.trange(H, L, C, k)", "rollover": "0.0", "symboltype": "1.0", "minutes": "float(PER)", "q_presettlement": "S.dayago(D, Z, 3, 1)", "avgprice": "((O[k] + H[k] + L[k] + C[k]) / 4)", "medianprice": "((H[k] + L[k]) / 2)", "typicalprice": "((H[k] + L[k] + C[k]) / 3)",
}
SERIES = {"open": "O", "o": "O", "high": "H", "h": "H", "low": "L", "l": "L", "close": "C", "c": "C", "vol": "V", "v": "V", "volume": "V"}
F = {
    "average": ("sx", "S.ma({0}, k, {1})"), "xaverage": ("xx", "S.smooth({0}, {r}, k, 2 / ({1} + 1))"), "sma": ("xxx", "S.smooth({0}, {r}, k, ({2}) / ({1}))"), "waverage": ("sx", "S.wma({0}, k, {1})"), "smoothedaverage": ("xx", "S.smooth({0}, {r}, k, 1 / ({1}))"),
    "highest": ("sx", "S.hhv({0}, {r}, k, max({1}, 1))"), "lowest": ("sx", "S.llv({0}, {r}, k, max({1}, 1))"), "highestbar": ("sx", "S.hhvbars({0}, k, {1})"), "lowestbar": ("sx", "S.llvbars({0}, k, {1})"), "summation": ("sx", "S.total({0}, {r}, k, {1})"),
    "standarddev": ("sxx", "S.spread({0}, k, {1}, 3 if {2} == 1 else 1)"), "varianceps": ("sxx", "S.spread({0}, k, {1}, 2 if {2} == 1 else 0)"), "crossover": ("ss", "S.cross({0}, {1}, k)"), "crossunder": ("ss", "S.cross({1}, {0}, k)"), "crossabove": ("ss", "S.cross({0}, {1}, k)"),
    "crossbelow": ("ss", "S.cross({1}, {0}, k)"), "countif": ("sx", "S.count({0}, {r}, k, {1})"), "nthcon": ("sx", "S.nth({0}, k, {1})"), "avgtruerange": ("x", "S.ma({t}, k, {0})"), "momentum": ("sx", "({0}[k] - S.ref({0}, k, {1}))"), "avgdeviation": ("sx", "S.spread({0}, k, {1}, 5)"),
    "linearregslope": ("sx", "S.line({0}, k, {1}, 0)"), "linearregvalue": ("sxx", "S.line({0}, k, {1}, 1)"), "coefficientr": ("ssx", "S.together({0}, {1}, k, {2}, 1)"), "abs": ("x", "abs({0})"), "intpart": ("x", "S.whole({0})"), "int": ("x", "S.whole({0})"), "round": ("xx", "S.nround({0}, {1})"),
    "sqrt": ("x", "(math.sqrt({0}) if {0} >= 0 else nan)"), "sqr": ("x", "({0}) ** 2"), "square": ("x", "({0}) ** 2"), "mod": ("xx", "(math.fmod({0}, {1}) if {1} != 0 else nan)"), "log": ("x", "(math.log({0}) if {0} > 0 else nan)"), "ln": ("x", "(math.log({0}) if {0} > 0 else nan)"),
    "exp": ("x", "math.exp({0})"), "power": ("xx", "({0}) ** ({1})"), "sign": ("x", "(1.0 if {0} > 0 else -1.0 if {0} < 0 else 0.0)"), "opend": ("x", "S.dayago(D, Z, 0, {0})"), "highd": ("x", "S.dayago(D, Z, 1, {0})"), "lowd": ("x", "S.dayago(D, Z, 2, {0})"), "closed": ("x", "S.dayago(D, Z, 3, {0})"),
    "atan": ("x", "math.atan({0})"), "arctangent": ("x", "math.degrees(math.atan({0}))"), "sin": ("x", "math.sin({0})"), "cos": ("x", "math.cos({0})"), "pivothigh": None, "swinghigh": None, "not": ("x", "(0.0 if S.yes({0}) else 1.0)"), "getglobalvar": ("x", "G[int({0})]"),
    "timetominutes": ("x", "S.tomins({0})"), "extremes": None,
}
F |= {k + "fc": F[k] for k in ("average", "highest", "lowest", "summation")}


class TbError(Exception):
    pass


class Unit:
    def __init__(self, line, text):
        self.line, self.text, self.error, self.source, self.orders, self.asked, self.day, self.live, self.series, self.late = line, text, None, None, [], {}, False, True, [], False


def bare(text):
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text).translate(WIDE)


def is_script(text) -> bool:
    return bool(re.search(r"(?im)^[ \t]*(?:params|vars)\b", text) and re.search(r"(?im)^[ \t]*begin\b", text) and ORDER.search(text))


def units(text) -> list:
    text, out = bare(text), []
    for m in [*SCRIPT.finditer(text)] or [*BARE.finditer(text)]:
        if not ORDER.search(m["body"]):
            continue
        u = Unit(text.count("\n", 0, m.start("body")) + 1, m["body"])
        try:
            Maker(u).make(m.groupdict().get("params") or "", m.groupdict().get("vars") or "")
        except TbError as e:
            u.error = str(e)
        out.append(u)
    return out


class Maker:
    LEVELS = (("or", "||"), ("and", "&&"), ("==", "!=", "<>", ">", "<", ">=", "<="), ("+", "-"), ("*", "/", "%"), ("^",))

    def __init__(self, u):
        self.u, self.kinds, self.first, self.places, self.lines, self.deep, self.arrays, self.temps, self.count, self.i, self.toks = u, {}, {}, {}, [], 1, 0, 0, 0, 0, []

    # ---- text
    def read(self, text):
        out, at, text = [], 0, text.rstrip()
        while at < len(text):
            m = TOKEN.match(text, at)
            if not m:
                rest = text[at:].lstrip()
                if not rest:
                    break
                raise TbError(f"line {self.u.line + text.count(chr(10), 0, at)}: cannot read {rest[:20]!r}")
            kind = m.lastgroup
            v = m[kind]
            if kind == "name":
                v = v.lower()
                head, _, tail = v.partition(".")
                if tail:
                    if not re.fullmatch(r"data[01]", head):
                        raise TbError(f"another market ({head})")
                    v = tail
            out.append((kind, v))
            at = m.end()
        return out

    def peek(self, d=0):
        return self.toks[self.i + d][1] if self.i + d < len(self.toks) else None

    def take(self, want=None):
        v = self.peek()
        if v is None or want and v != want:
            raise TbError(f"{want or 'more'} expected, {v!r} found after {' '.join(t[1] for t in self.toks[max(0, self.i - 6):self.i])}")
        self.i += 1
        return v

    def declare(self, text, params):
        for m in DECLARED.finditer(text):
            kind = m[1].lower()
            for part in re.split(r",(?![^(]*\))", m[2]):
                q = re.match(r"\s*([^\W\d]\w*)\s*(?:\((.*)\))?\s*$", part, re.S)
                if not q:
                    raise TbError(f"declaration {part.strip()[:30]!r}")
                n, first = q[1].lower(), (q[2] or "").strip()
                self.kinds[n] = "string" if kind.startswith("string") else "series" if kind.endswith("series") else "param" if params else "number"
                if self.kinds[n] == "string":
                    continue
                first = {"": "0", "false": "0", "true": "1", "invalidnumeric": "nan"}.get(first.lower(), first)
                try:
                    v = float(eval(first, {"__builtins__": {}}, {"nan": nan})) if re.fullmatch(r"[-+*/.()\d\seE]+|nan", first) else None      # noqa: S307 - digits and signs
                except (SyntaxError, ZeroDivisionError, TypeError):
                    v = None
                if v is None:
                    raise TbError(f"{n} begins with {first[:30]}")
                self.first[n] = v
                if self.kinds[n] == "series":
                    self.places[n] = self.array(v)

    def array(self, first=nan):
        self.u.series.append(first)
        self.arrays += 1
        return f"A[{self.arrays - 1}]"

    # ---- statements
    def out(self, line):
        self.lines.append("    " * self.deep + line)

    def make(self, params, vars_):
        self.declare(params, True)
        self.declare(vars_, False)
        self.adds = bool(re.search(r"(?i)\b(?:currentcontracts|currententries|lastentryprice|barssincelastentry)\b", self.u.text))
        self.toks = self.read(self.u.text)
        self.locals = sorted(n for n, k in self.kinds.items() if k == "number")
        for n in self.locals:
            self.out(f"x_{n} = {self.first[n]!r}")
        while self.i < len(self.toks):
            self.statement()
        if not self.u.orders:
            raise TbError("no order")
        pars = "".join(f"x_{n} = {self.first[n]!r}\n" for n, k in self.kinds.items() if k == "param")
        self.u.arrays = self.arrays
        self.u.source = pars + HEAD + "\n".join(self.lines) + "\n    return\n" + WALK

    def statement(self):
        v = self.peek()
        if v == ";":
            self.i += 1
        elif v == "{":
            self.i += 1
            self.out("if True:")
            self.deep += 1
            self.out("pass")
            while self.peek() != "}":
                self.statement()
            self.i += 1
            self.deep -= 1
        elif v == "begin":
            raise TbError("begin inside")
        elif v == "if":
            self.i += 1
            self.take("(")
            c = self.expr()
            self.take(")")
            self.out(f"if S.yes({c}):")
            self.block()
            if self.peek() == ";" and self.peek(1) == "else":
                self.i += 1
            if self.peek() == "else":
                self.i += 1
                self.out("else:")
                self.block()
        elif v == "for":
            self.i += 1
            par = self.peek() == "("
            self.i += par
            n = self.take()
            self.take("=")
            a = self.expr()
            step = self.take()
            if step not in ("to", "downto"):
                raise TbError("for without to")
            b = self.expr()
            if par:
                self.take(")")
            self.kinds.setdefault(n, "number")
            self.count += 1
            d = 1 if step == "to" else -1
            self.out(f"for q{self.count} in range(int({a}), int({b}) + {d}, {d}):")
            self.deep += 1
            self.out(self.target(n) + f" = float(q{self.count})")
            self.deep -= 1
            self.block()
        elif v == "while":
            self.i += 1
            self.take("(")
            mark = len(self.lines)
            c = self.expr()
            if len(self.lines) != mark:
                raise TbError("a function in the condition of while")
            self.take(")")
            self.count += 1
            self.out(f"w{self.count} = 0")
            self.out(f"while S.yes({c}) and w{self.count} < 100000:")
            self.deep += 1
            self.out(f"w{self.count} += 1")
            self.deep -= 1
            self.block()
        elif v in ("return", "break", "continue") and self.peek(1) in (";", "}", None):
            self.i += 1
            self.out(v)
        elif self.toks[self.i][0] != "name":
            raise TbError(f"{v!r} where a statement should be, after {' '.join(t[1] for t in self.toks[max(0, self.i - 6):self.i])}")
        elif QUIET.match(v):
            self.skip()
        elif v in ("buy", "sellshort", "sell", "buytocover"):
            self.i += 1
            self.order(v)
        elif v in ("a_sendorder", "a_buy", "a_sell"):
            raise TbError("orders to the account (" + v + ")")
        elif v == "setexitonclose":
            self.skip()
            self.u.day = True
            self.out("if T[10, k] == 0:")
            self.deep += 1
            for w in ("sell", "buytocover"):
                self.order(w)
            self.deep -= 1
        elif v == "setglobalvar":
            self.i += 2
            a = self.expr()
            self.take(",")
            b = self.expr()
            self.take(")")
            self.out(f"G[int({a})] = {b}")
        else:
            self.let()

    def skip(self):
        deep = 0
        while self.i < len(self.toks) and (deep or self.peek() not in (";", "}")):
            deep += {"(": 1, ")": -1}.get(self.peek(), 0)
            self.i += 1

    def block(self):
        self.deep += 1
        self.out("pass")
        self.statement()
        self.deep -= 1

    def target(self, n):
        k = self.kinds.get(n)
        if k == "series":
            return self.places[n] + "[k]"
        if k in ("number", "param"):
            return "x_" + n
        raise TbError(f"{n} is not declared")

    def let(self):
        n = self.take()
        if self.kinds.get(n) == "string":
            return self.skip()
        if self.peek() == "[" and self.peek(1) == "0":
            self.i += 3
        op = self.take()
        if op == "(":
            raise TbError(f"the function {n}")
        t = self.target(n)
        if self.kinds[n] == "param":
            raise TbError(f"the parameter {n} is changed")
        if op in ("++", "--"):
            self.out(f"{t} {op[0]}= 1")
        elif op in ("=", "+=", "-="):
            self.out(f"{t} {op} float({self.expr()})")
        else:
            raise TbError(f"{n} {op}")

    def order(self, what):
        args, tokens = [], []
        if self.peek() == "(":
            self.i += 1
            while self.peek() != ")":
                a = self.i
                args.append(self.expr())
                tokens.append([t[1] for t in self.toks[a:self.i]])
                if self.peek() == ",":
                    self.i += 1
            self.i += 1
        self.u.orders.append(what)
        lots = args[0] if args else "0.0"
        price = args[1] if len(args) > 1 else "C[k]"
        waits = len(args) < 2 or tokens[1] in (["close"], ["c"], ["(", "close", ")"])
        code = {"buy": 1, "sellshort": 2, "buytocover": 3, "sell": 4}[what]
        self.out(f"S.deal(P, Q, {code}, {len(self.u.orders) - 1}, float({lots}), float({price}), {waits}, END[i], {self.adds}, SC[i], k, i, fi, fq, fp)")

    # ---- values
    def expr(self, level=0):
        if level == len(self.LEVELS):
            return self.unary()
        a = self.expr(level + 1)
        while self.peek() in self.LEVELS[level] and self.toks[self.i][0] != "str":
            op = self.take()
            b = self.expr(level + 1)
            if op in ("or", "||", "and", "&&"):
                a = f"(1.0 if S.yes({a}) {'or' if op in ('or', '||') else 'and'} S.yes({b}) else 0.0)"
            elif level == 2:
                near = {"==": "S.same({0}, {1})", "!=": "not S.same({0}, {1})", "<>": "not S.same({0}, {1})"}.get(op, "{0} " + op + " {1}")
                a = f"(1.0 if {near.format(a, b)} else 0.0)"
            elif op == "/":
                a = f"S.part({a}, {b})"
            elif op == "%":
                a = f"math.fmod({a}, {b})"
            else:
                a = f"({a} {'**' if op == '^' else op} {b})"
        return a

    def unary(self):
        v = self.peek()
        if v in ("-", "+"):
            self.i += 1
            return f"({v}{self.unary()})"
        if v == "!" or v == "not" and self.peek(1) != "(":
            self.i += 1
            return f"(0.0 if S.yes({self.unary()}) else 1.0)"
        return self.atom()

    def atom(self):
        if self.i >= len(self.toks):
            raise TbError("ends inside a value")
        kind, v = self.toks[self.i]
        self.i += 1
        if kind == "num":
            if re.fullmatch(r"0?\.15(?:0[1-9]|1\d)(?:\d\d)?", v):
                self.u.late = True
            return repr(float(v))
        if kind == "str":
            return "nan"
        if v == "(":
            e = self.expr()
            self.take(")")
            return self.behind(f"({e})", None)
        if kind != "name":
            raise TbError(f"{v!r} where a value should be")
        if v in ("time", "currenttime", "hour", "minute", "entrytime", "exittime", "barssincetoday"):
            self.u.day = True
        k = self.kinds.get(v)
        if k == "series":
            return self.behind(self.places[v] + "[k]", self.places[v])
        if k == "string":
            return "nan"
        if k:
            return "x_" + v
        if v in SERIES:
            if self.peek() == "(" and self.peek(1) == ")":
                self.i += 2
            return self.behind(WORDS[v], SERIES[v])
        if v in ("max", "min"):
            got = self.args()
            a = got[0]
            for b in got[1:]:
                a = f"S.{v}2({a}, {b})"
            return self.behind(a, None)
        if v in ("iif", "iff"):
            got = self.args()
            if len(got) != 3:
                raise TbError("iif with " + str(len(got)) + " arguments")
            return self.behind(f"({got[1]} if S.yes({got[0]}) else {got[2]})", None)
        if v in ("floor", "ceiling"):
            got = self.args()
            f, step = "math." + v.replace("ceiling", "ceil"), got[1] if len(got) > 1 else "1.0"
            return f"S.steps({got[0]}, {step}, {v == 'ceiling'})"
        if v in ("text", "trim", "gettbprofilestring", "formulaname", "symbolname", "symbol", "datetimetostring"):
            if self.peek() == "(":
                self.args()
            return "nan"
        if v in F and F[v] and (self.peek() == "(" or v not in WORDS):
            return self.behind(self.call(v), None)
        if v in WORDS:
            if self.peek() == "(" and self.peek(1) == ")":
                self.i += 2
            return self.behind(WORDS[v], None)
        raise TbError(f"the {'function' if self.peek() == '(' else 'word'} {v}")

    def behind(self, code, series):
        """x[n]"""
        while self.peek() == "[":
            self.i += 1
            n = self.expr()
            self.take("]")
            if series is None:
                series = self.array()
                self.out(f"{series}[k] = {code}")
            code, series = f"S.ref({series}, k, {n})", None
        return code

    def args(self, kinds=""):
        self.take("(")
        out = []
        while self.peek() != ")":
            v, nxt = self.peek(), self.peek(1)
            if len(out) < len(kinds) and kinds[len(out)] == "s" and nxt in (",", ")") and (v in SERIES and v not in self.kinds or self.kinds.get(v) == "series"):
                self.i += 1
                out.append(self.places.get(v) or SERIES[v])
            else:
                e = self.expr()
                if len(out) < len(kinds) and kinds[len(out)] == "s":
                    a = self.array()
                    self.out(f"{a}[k] = {e}")
                    e = a
                out.append(e)
            if self.peek() == ",":
                self.i += 1
        self.i += 1
        return out

    def call(self, v):
        kinds, tpl = F[v]
        got = self.args(kinds) if self.peek() == "(" else []
        if len(got) < len(kinds):
            if v in ("opend", "highd", "lowd", "closed", "round"):
                got.append("0.0")
            elif v in ("standarddev", "varianceps", "sma"):
                got.append("1.0")
            else:
                raise TbError(f"{v} with {len(got)} arguments")
        if "{t}" in tpl:
            a = self.array()
            self.out(f"{a}[k] = S.trange(H, L, C, k)")
            tpl = tpl.replace("{t}", a)
        while "{r}" in tpl:
            tpl = tpl.replace("{r}", self.array(), 1)
        for i, (g, kd) in enumerate(zip(got, kinds)):
            if kd == "x" and tpl.count("{%d}" % i) > 1 and not re.fullmatch(r"[\w.]+", g):
                self.count += 1
                self.out(f"t{self.count} = float({g})")
                g = f"t{self.count}"
            tpl = tpl.replace("{%d}" % i, g)
        return f"({tpl})"


HEAD = """@njit(error_model="numpy")
def body(i, k, SC, END, CLK, O, H, L, C, V, T, A, G, D, Z, P, Q, PER, TICK, fi, fq, fp):
"""
WALK = """

@njit(error_model="numpy")
def walk(i0, BAR, SO, SH, SL, SC, SV, END, CLK, O, H, L, C, V, T, A, FIRST, G, D, NEW, PER, TICK, LINES, fi, fq, fp):
    P, Q, B, Z = S.position(), np.full(LINES, -1.0), FIRST.copy(), -1
    for i in range(len(SC)):
        k = BAR[i]
        fresh = k != P[21]
        S.step(P, i, k, SO, SH, SL, SC, SV, O, H, L, C, V, True, 0)
        if fresh and NEW[k]:
            Z += 1
        S.dayon(D, Z, SO[i], SH[i], SL[i], SC[i])
        if fresh and k > 0:
            B[:] = A[:, k - 1]
        A[:, k] = B
        P[29] = 1.0 if i >= i0 else 0.0
        had = P[18]
        body(i, k, SC, END, CLK, O, H, L, C, V, T, A, G, D, Z, P, Q, PER, TICK, fi, fq, fp)
        if P[18] != had:
            B[:] = A[:, k]
            if P[18] >= len(fi):
                break
    return int(P[18])
"""


def build(unit):
    space = {"np": np, "math": math, "nan": nan, "S": S, "njit": njit}
    exec(compile(unit.source, "tradeblazer", "exec"), space)      # noqa: S102 - our own Python, made above out of numbers, declared names and the tables
    return space["walk"]


def run(unit, walk, m):
    ts, bar, so, sh, sl, sc, sv = m.fine
    n = len(m.t)
    first = int(np.searchsorted(ts, m.t[min(m.first, n - 1)]))
    end = np.r_[bar[1:] != bar[:-1], True]
    clock = m.shown(ts)
    new = np.r_[True, m.T[8, 1:] <= m.T[8, :-1]]
    size = 8192
    while True:
        O, H, L, C, V = (np.full(n, nan) for _ in range(5))
        A = np.full((max(unit.arrays, 1), n), nan)
        fi, fq, fp = np.zeros(size, np.int64), np.zeros(size), np.zeros(size)
        got = walk(first, bar, so, sh, sl, sc, sv, end, clock, O, H, L, C, V, m.T, A, np.array(unit.series or [nan]), np.zeros(500), np.full((4, int(new.sum()) + 1), nan), new, m.minutes, 1.0, len(unit.orders), fi, fq, fp)
        if got < size:
            break
        size *= 8
        if size > 3_000_000:
            raise OverflowError("orders without end")
    fi, fq = fi[:got], fq[:got] / (abs(fq[0]) if got else 1.0)
    return ts[fi], fq, fp[:got], fi, sc
