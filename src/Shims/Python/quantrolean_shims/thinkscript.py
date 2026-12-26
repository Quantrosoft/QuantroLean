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
"""thinkScript, the language of thinkorswim's charts: reading a strategy and working it out bar by bar.

Written from the language's public description; a study a strategy names by its built-in name is one of thinkscript_studies.txt (own
formulas in the same language). `Program(text)` reads a file, `Program.run(chart, sets)` works it out on a `Chart` and returns the fills.

- [CLOSED-BARS] everything is worked out at the end of a bar with what is known then. A larger period (close(period = DAY)) is the day so
  far, not the day as it ended; HighestAll and its like see the bars up to the present one; GetLastDay() is the present day.
- [KNOWN-LATER] a condition that reads k bars ahead (`close[-1] > ...`) is known k bars later and its order leaves then. One that asks the
  next bar's open alone is filled at that open. One that asks the next bar's high or low against a price is an order resting at that price.
- [NEXT-OPEN] an order goes to the market at the end of the bar whose condition holds and gets the next bar's open, whatever price the
  strategy asks for: the platform books `close`, `low` or a level it has passed, which nobody can have any more. `close[-1]` is an order
  for the next bar's close. How much better the asked prices were is told: `asked_bp`.
- [ONE-ENTRY] one entry in a direction, the platform's own setting. ..._AUTO closes what is open the other way and opens; ..._TO_OPEN
  opens only when nothing is open the other way. A closing order closes all unless its size is a part by the author's own word.
- [FROM-WHERE] a study begins at the first bar where every value it looks back to is there; a value that refers to itself is 0 before.
- [SIZE-ZERO] a size that comes to nothing at every order (a hundred dollars' worth of an index) is one unit.
- NaN stays NaN through sums, comparisons and `if`; `no and NaN` is no, `yes or NaN` is yes; an order whose condition is NaN is none.
- What only paints (plots' looks, labels, bubbles, alerts) is read and dropped."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

nan = float("nan")


class Refused(Exception):
    """what the strategy asks for is not there: names it"""


# ---- reading -----------------------------------------------------------------------------------------------------------------------
TOKEN = re.compile(r"""\s+|\#[^\n]*|(?P<str>"[^"\n]*"|'[^'\n]*')|(?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?![A-Za-z_]))"""
                   r"""|(?P<id>[A-Za-z_$][A-Za-z_0-9$]*|\d+[A-Za-z_][A-Za-z_0-9]*)|(?P<op><=|>=|==|!=|<>|&&|\|\||[-+*/%<>=!(){}\[\];:,.?])|(?P<bad>.)""")
STATEMENT = ("input", "def", "rec", "plot", "addorder", "declare", "script", "switch", "if", "profile", "assert", "alert")
PLAIN = str.maketrans({"\u00a0": " ", "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'", "\u2013": "-", "\u2212": "-", "\ufeff": " "})


class Bad(Exception):
    pass


def words(text: str) -> list:
    out = []
    for m in TOKEN.finditer(text.translate(PLAIN)):
        k = m.lastgroup
        if k:
            s = m.group()
            out.append((k, s[1:-1] if k == "str" else s, s.lower() if k in ("id", "op") else "", m.start()))
    return out + [("end", "", "", len(text))]


def plain(name: str) -> str:
    """an input's or a plot's name as a call may write it: "k period", K_Period, kperiod"""
    return re.sub(r"[ _]", "", name.lower())


class Reader:
    """statements: (input, name, expression | (enum, values, default)), (set, name, expression | None, plot?), (if, condition, then, else),
    (switch, expression, [(label | None, statements)]), (script, name, statements), (order, arguments)"""

    def __init__(self, text: str):
        self.t, self.p, self.skipped, self.text = words(text), 0, [], text

    def at(self, *ws, k=0):
        return self.t[min(self.p + k, len(self.t) - 1)][2] in ws

    def take(self, w=None):
        x = self.t[self.p]
        if w is not None and x[2] != w:
            raise Bad(f"'{w}' expected, '{x[1]}' found")
        self.p = min(self.p + 1, len(self.t) - 1)
        return x

    def name(self):
        x = self.take()
        if x[0] not in ("id", "str"):
            raise Bad(f"a name expected, '{x[1]}' found")
        return x[1].lower()

    def end(self):
        return self.t[self.p][0] == "end"

    def program(self, inside=False):
        out = []
        while not self.end() and not (inside and self.at("}")):
            start = self.p
            try:
                self.statement(out)
            except Bad as e:
                line = self.text.count("\n", 0, self.t[start][3]) + 1
                self.skipped.append(f"line {line}: {e}")
                self.p = start + 1
                while not self.end():       # the next line that begins like a statement
                    pos = self.t[self.p][3]
                    if self.at(*STATEMENT) and not self.text[self.text.rfind("\n", 0, pos) + 1:pos].strip():
                        break
                    if inside and self.at("}"):
                        break
                    self.p += 1
        return out

    def block(self):
        if self.at("{"):
            self.take()
            out = self.program(True)
            self.take("}")
            return out
        out = []
        self.statement(out)
        return out

    def stop(self):
        if not self.at("}") and not self.end():
            self.take(";")

    def statement(self, out):
        w = self.t[self.p][2]
        if w == ";":
            self.take()
        elif w == "declare":
            while not self.at(";") and not self.end():
                self.take()
            self.stop()
        elif w == "input":
            self.take()
            n = self.name()
            self.take("=")
            out.append(("input", n, self.names() if self.at("{") else self.expression()))
            self.stop()
        elif w in ("def", "rec", "plot"):
            self.take()
            while True:
                n = self.name()
                e = None
                if self.at("="):
                    self.take()
                    e = self.names() if self.at("{") else self.expression()
                out.append(("set", n, e, w == "plot"))
                if not self.at(","):
                    break
                self.take()
            self.stop()
        elif w == "if":
            self.take()
            c = self.expression()
            if self.at("then"):
                self.take()
            a, b = self.block(), []
            if self.at(";") and self.at("else", k=1):
                self.take()
            if self.at("else"):
                self.take()
                b = self.block()
            out.append(("if", c, a, b))
        elif w == "switch":
            self.take()
            self.take("(")
            e, cases = self.expression(), []
            self.take(")")
            self.take("{")
            while not self.at("}"):
                if self.at("default"):
                    self.take()
                    label = None
                else:
                    self.take("case")
                    label = self.take()[1].lower()
                    while not self.at(":"):
                        label += self.take()[1].lower()
                self.take(":")
                body = []
                while not self.at("case", "default", "}"):
                    self.statement(body)
                cases.append((label, body))
            self.take("}")
            out.append(("switch", e, cases))
        elif w == "script":
            self.take()
            n = self.name()
            self.take("{")
            body = self.program(True)
            self.take("}")
            out.append(("script", n, body))
        elif w == "addorder" and self.at("(", k=1):
            self.take()
            out.append(("order", self.arguments()))
            self.stop()
        elif self.t[self.p][0] in ("id", "str") and self.at("=", k=1):
            n = self.name()
            self.take()
            out.append(("set", n, self.expression(), None))
            self.stop()
        elif self.t[self.p][0] == "id" and self.at("(", ".", k=1) or w == "profile":        # what only paints
            deep = 0
            while not self.end() and not (deep == 0 and self.at(";", "}")):
                deep += self.at("(", "{") - self.at(")", "}")
                self.take()
            self.stop()
        else:
            raise Bad(f"'{self.t[self.p][1]}' begins no statement")

    def names(self):
        """{default a, b, "c d"}: ("enum", the names, the default one)"""
        self.take("{")
        values, default = [], None
        while not self.at("}"):
            d = self.at("default") and self.t[self.p + 1][2] not in (",", "}")
            if d:
                self.take()
            v = self.take()[1]
            while not self.at(",", "}"):
                v += self.take()[1]
            values.append(v.lower())
            default = v.lower() if d else default
            if self.at(","):
                self.take()
        self.take("}")
        if not values:
            raise Bad("a choice of nothing")
        return "enum", values, default or values[0]

    def arguments(self):
        self.take("(")
        out = []
        while not self.at(")"):
            if self.t[self.p][0] in ("id", "str") and self.at("=", k=1):
                n = plain(self.name())
                self.take()
                out.append((n, self.expression()))
            else:
                out.append((None, self.expression()))
            if self.at(","):
                self.take()
            elif not self.at(")"):
                raise Bad(f"',' or ')' expected, '{self.t[self.p][1]}' found")
        self.take(")")
        return out

    def expression(self):
        if self.at("if") and not (self.at("(", k=1) and self.is_call()):
            self.take()
            c = self.expression()
            self.take("then")
            a = self.expression()
            b = ("num", 0.0)
            if self.at("else"):
                self.take()
                b = self.expression()
            return ("if", c, a, b)
        if self.at("fold"):
            self.take()
            n = self.name()
            self.take("=")
            lo = self.expression()
            self.take("to")
            hi, acc, init, go = self.expression(), None, ("num", 0.0), None
            if self.at("with"):
                self.take()
                acc = self.name()
                if self.at("="):
                    self.take()
                    init = self.expression()
            if self.at("while"):
                self.take()
                go = self.expression()
            self.take("do")
            return ("fold", n, lo, hi, acc, init, go, self.expression())
        return self.either()

    def is_call(self):
        """If(condition, a, b), the function: a comma at the depth of its bracket and no `then` after it"""
        deep, commas = 0, 0
        for i in range(self.p + 1, len(self.t)):
            w = self.t[i][2]
            deep += (w in ("(", "[")) - (w in (")", "]"))
            commas += w == "," and deep == 1
            if deep == 0:
                return commas == 2
        return False

    def either(self):
        a = self.both()
        while self.at("or", "||"):
            self.take()
            a = ("bin", "or", a, self.branch(self.both))
        return a

    def both(self):
        a = self.compare()
        while self.at("and", "&&"):
            self.take()
            a = ("bin", "and", a, self.branch(self.compare))
        return a

    def branch(self, usual):
        return self.expression() if self.at("if", "fold") else usual()

    def compare(self):
        a = self.total()
        while True:
            if self.at("<", ">", "<=", ">=", "==", "!=", "<>", "="):
                op = self.take()[2]
                a = ("bin", {"<>": "!=", "=": "=="}.get(op, op), a, self.branch(self.total))
            elif self.at("equals"):
                self.take()
                a = ("bin", "==", a, self.total())
            elif self.at("is") or self.at("equal") and self.at("to", k=1):
                if self.at("is"):
                    self.take()
                no = self.at("not")
                if no:
                    self.take()
                if self.at("greater", "less"):
                    op = ">" if self.take()[2] == "greater" else "<"
                    self.take("than")
                    if self.at("or"):
                        for w in ("or", "equal", "to"):
                            self.take(w)
                        op += "="
                    a = ("bin", op, a, self.total())
                elif self.at("equal"):
                    self.take()
                    self.take("to")
                    a = ("bin", "==", a, self.total())
                elif self.at("between"):
                    a = self.between(a)
                elif self.at("true", "false", "yes", "no"):
                    a = a if self.take()[2] in ("true", "yes") else ("un", "!", a)
                else:
                    raise Bad(f"'is {self.t[self.p][1]}' means nothing here")
                a = ("un", "!", a) if no else a
            elif self.at("between"):
                a = self.between(a)
            elif self.at("crosses"):
                self.take()
                way = self.take()[2] if self.at("above", "below") else "any"
                a = ("cross", way, a, self.total())
            elif self.at("within"):
                self.take()
                n = self.total()
                if self.at("bars", "bar"):
                    self.take()
                a = ("call", "within", [(None, a), (None, n)], None)
            else:
                return a

    def between(self, a):
        self.take()
        lo = self.total()
        self.take("and")
        return ("bin", "and", ("bin", ">=", a, lo), ("bin", "<=", a, self.total()))

    def total(self):
        a = self.product()
        while self.at("+", "-"):
            op = self.take()[2]
            a = ("bin", op, a, self.branch(self.product))
        return a

    def product(self):
        a = self.sign()
        while self.at("*", "/", "%"):
            op = self.take()[2]
            a = ("bin", op, a, self.branch(self.sign))
        return a

    def sign(self):
        if self.at("-", "+", "!", "not"):
            op = self.take()[2]
            a = self.sign()
            if op == "-" and a[0] == "num":
                return ("num", -a[1])
            return a if op == "+" else ("un", "-" if op == "-" else "!", a)
        return self.value()

    def value(self):
        x = self.take()
        if x[0] == "num":
            a = ("num", float(x[1]))
        elif x[0] == "str":
            a = ("str", x[1].lower())
        elif x[2] == "(":
            a = self.expression()
            self.take(")")
        elif x[2] == "reference":
            n = self.name()
            a = ("call", n, self.arguments() if self.at("(") else [], None)
        elif x[0] == "id":
            a = ("call", x[2], self.arguments(), None) if self.at("(") else ("id", x[2])
        else:
            raise Bad(f"'{x[1]}' begins no value")
        while True:
            if self.at("["):
                self.take()
                a = ("back", a, self.expression())
                self.take("]")
            elif self.at("."):
                self.take()
                n = self.name()
                if self.at("("):
                    self.arguments()
                a = ("call", a[1], a[2], n) if a[0] == "call" else ("dot", a, n)
            elif self.at("from") or self.t[self.p][0] in ("num", "id") and self.at("bars", "bar", k=1) and self.at("ago", k=2):
                if self.at("from"):
                    self.take()
                n = self.sign()
                self.take("bars" if self.at("bars") else "bar")
                self.take("ago")
                a = ("back", a, n)
            else:
                return a


# ---- what is worked out ------------------------------------------------------------------------------------------------------------
class V:
    """a value: `k` a constant (number or text), else `full`, one number for every bar of its grid, and `live`, one for every bar of the
    chart: the grid's bar as it stood then. `off`: the first bar of the grid where all it looks back to is there"""
    __slots__ = ("k", "full", "live", "grid", "off")

    def __init__(self, full=None, live=None, grid=None, off=0, k=None):
        self.k, self.full, self.live, self.grid, self.off = k, full, full if live is None else live, grid, off


class Grid:
    """a larger period made of the chart's bars: `g` the number of its bar at every bar of the chart"""

    def __init__(self, key, chart, seconds):
        self.key = seconds
        self.g = np.concatenate([[0], np.cumsum(np.diff(key) != 0)]).astype(np.int64)
        self.n = int(self.g[-1]) + 1
        first = np.flatnonzero(np.concatenate([[True], np.diff(self.g) != 0]))
        last = np.concatenate([first[1:], [len(key)]]) - 1
        s = pd.Series(self.g)
        self.px = {"open": (chart.px["open"][first], chart.px["open"][first][self.g])}
        for k, f in (("high", "max"), ("low", "min"), ("volume", "sum")):
            live = getattr(pd.Series(chart.px[k]).groupby(s, sort=False), "cum" + f)().to_numpy()
            self.px[k] = (live[last], live)
        self.px["close"] = (chart.px["close"][last], chart.px["close"])


PERIODS = {"MIN": 60, "TWO_MIN": 120, "THREE_MIN": 180, "FOUR_MIN": 240, "FIVE_MIN": 300, "TEN_MIN": 600, "FIFTEEN_MIN": 900, "TWENTY_MIN": 1200,
           "THIRTY_MIN": 1800, "HOUR": 3600, "TWO_HOURS": 7200, "FOUR_HOURS": 14400, "DAY": 86400, "TWO_DAYS": 172800, "THREE_DAYS": 259200,
           "FOUR_DAYS": 345600, "WEEK": 604800, "MONTH": 2592000, "OPT_EXP": 2592001, "QUARTER": 7776000, "YEAR": 31536000}


class Chart:
    """bars of one market: `t` their starts in seconds (UTC), prices, the size of a bar in seconds, the size of a tick. `other(name)` gives
    another market's bars as (t, prices) or None"""

    def __init__(self, t, o, h, l, c, v, seconds, symbol="", tick=0.01, day_end=17, other=None):  # noqa: E741
        self.t, self.seconds, self.symbol, self.tick, self.other = np.asarray(t, np.int64), int(seconds), symbol, tick, other
        self.px = {k: np.asarray(x, float) for k, x in zip(("open", "high", "low", "close", "volume"), (o, h, l, c, v))}
        self.n, self.grids = len(self.t), {}
        if self.seconds >= 86400:
            self.local = pd.DatetimeIndex(pd.to_datetime(self.t, unit="s"))
            self.day = self.t // 86400
        else:
            self.local = pd.DatetimeIndex(pd.to_datetime(self.t, unit="s", utc=True)).tz_convert("America/New_York").tz_localize(None)
            shifted = self.local + pd.Timedelta(hours=24 - day_end) if day_end else pd.DatetimeIndex(pd.to_datetime(self.t, unit="s"))
            self.day = shifted.to_numpy("datetime64[D]").astype(np.int64)
        self.dates = pd.DatetimeIndex(self.day.astype("datetime64[D]"))

    def grid(self, seconds):
        if seconds not in self.grids:
            if seconds < 86400:
                key = self.t // seconds
            elif seconds < 604800:
                key = self.day // (seconds // 86400)
            else:
                d = self.dates
                key = {604800: lambda: (self.day + 3) // 7, 7776000: lambda: d.year * 4 + d.quarter, 31536000: lambda: d.year}.get(seconds, lambda: d.year * 12 + d.month)()
            self.grids[seconds] = Grid(np.asarray(key), self, seconds)
        return self.grids[seconds]


def shifted(a, k):
    out = np.full(len(a), nan)
    if abs(k) < len(a):
        if k >= 0:
            out[k:] = a[:len(a) - k]
        else:
            out[:k] = a[-k:]
    return out


def compared(f):
    def g(a, b):
        r = f(a, b).astype(float)
        return np.where(np.isnan(a) | np.isnan(b), nan, r)
    return g


def v_and(a, b):
    return np.where((a == 0) | (b == 0), 0.0, np.where(np.isnan(a) | np.isnan(b), nan, 1.0))


def v_or(a, b):
    return np.where((a != 0) & ~np.isnan(a) | (b != 0) & ~np.isnan(b), 1.0, np.where(np.isnan(a) | np.isnan(b), nan, 0.0))


BIN = {"+": np.add, "-": np.subtract, "*": np.multiply, "/": lambda a, b: np.where(np.asarray(b) == 0, nan, np.divide(a, b)), "%": np.fmod, "and": v_and, "or": v_or,
       "<": compared(np.less), ">": compared(np.greater), "<=": compared(np.less_equal), ">=": compared(np.greater_equal),
       "==": compared(np.equal), "!=": compared(np.not_equal)}


def rounded(x, n=2.0):
    p = np.power(10.0, n)
    return np.sign(x) * np.floor(np.abs(x) * p + 0.5) / p


def stepped(f):
    def g(x, n=2.0):
        p = np.power(10.0, n)
        return f(np.round(x * p, 9)) / p
    return g


def chosen(c, a, b):
    return np.where(np.isnan(c), nan, np.where(c != 0, a, b))


# functions of single values: numpy on a whole row, the same on one number
EACH = {"absvalue": np.abs, "max": np.maximum, "min": np.minimum, "sqrt": np.sqrt, "sqr": np.square, "log": np.log, "lg": np.log10, "exp": np.exp, "power": np.power,
        "sign": np.sign, "floor": np.floor, "ceil": np.ceil, "round": rounded, "roundup": stepped(np.ceil), "rounddown": stepped(np.floor), "sin": np.sin, "cos": np.cos,
        "tan": np.tan, "atan": np.arctan, "asin": np.arcsin, "acos": np.arccos, "isnan": lambda x: np.isnan(x).astype(float), "if": chosen,
        "isinfinite": lambda x: np.isinf(x).astype(float), "neg": np.negative, "not": lambda x: np.where(np.isnan(x), nan, (x == 0).astype(float)),
        "yes": lambda x: np.where(np.isnan(x), 0.0, (x != 0).astype(float))}


def weights(name, n):
    k = np.arange(1, n + 1, dtype=float)
    if name == "wma":
        return k / k.sum()
    if n == 1:
        return np.ones(1)
    d = k - k.mean()        # the end of the straight line through the window (Inertia), its slope
    slope = d / (d * d).sum()
    return slope if name == "slope" else 1.0 / n + slope * d[-1]


# functions of the last n values, on the rows of a table
WINDOW = {"sum": lambda m: m.sum(1), "average": lambda m: m.mean(1), "highest": lambda m: table(np.nanmax, m), "lowest": lambda m: table(np.nanmin, m),
          "stdev": lambda m: m.std(1), "lindev": lambda m: np.abs(m - m.mean(1)[:, None]).mean(1), "within": lambda m: ((m != 0) & ~np.isnan(m)).any(1).astype(float)}
WINDOW |= {k: (lambda m, k=k: m @ weights(k, m.shape[1])) for k in ("wma", "inertia", "slope")}


def table(f, m):
    out = np.full(len(m), nan)
    ok = ~np.isnan(m).all(1)
    if ok.any():
        out[ok] = f(m[ok], axis=1)
    return out


def rolling(name, a, n):
    s = pd.Series(a)
    if name in ("highest", "lowest"):
        r = s.rolling(n, min_periods=1)
        return (r.max() if name == "highest" else r.min()).to_numpy(copy=True)
    if name in ("sum", "average"):
        r = s.rolling(n)
        return (r.sum() if name == "sum" else r.mean()).to_numpy(copy=True)
    if name == "within":
        return (pd.Series(((a != 0) & ~np.isnan(a)).astype(float)).rolling(n, min_periods=1).max()).to_numpy(copy=True)
    if name == "stdev":
        return np.sqrt(np.maximum(s.rolling(n).var(ddof=0).to_numpy(), 0)) if n > 1 else np.where(np.isnan(a), nan, 0.0)
    out = np.full(len(a), nan)
    if n > len(a):
        return out
    if name == "lindev":
        rows = np.lib.stride_tricks.sliding_window_view(a, n)
        for i in range(0, len(rows), 65536):
            out[n - 1 + i:n - 1 + i + 65536] = WINDOW[name](rows[i:i + 65536])
        return out
    level = np.nanmean(a) if name == "slope" or name == "inertia" else 0.0
    r = np.convolve(np.nan_to_num(a - level), weights(name, n)[::-1], "valid") + (level if name == "inertia" else 0.0)
    out[n - 1:] = np.where(s.rolling(n).count().to_numpy()[n - 1:] < n, nan, r)
    return out


def smoothed(a, alpha, first):
    """a value that moves by a part of its distance to the newest one; it begins with the first there is, or the mean of the first few"""
    out = np.full(len(a), nan)
    ok = np.flatnonzero(~np.isnan(a))
    if len(ok) < first:
        return out
    b = a[ok].copy()
    b[first - 1] = b[:first].mean()
    out[ok[first - 1:]] = pd.Series(b[first - 1:]).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    return out


# ---- names --------------------------------------------------------------------------------------------------------------------------
SIGNATURE = {k: tuple(v.split()) for k, v in {
    "average": "data length", "sum": "data length", "highest": "data length", "lowest": "data length", "stdev": "data length", "lindev": "data length", "wma": "data length",
    "inertia": "data length", "within": "data length", "expaverage": "data length", "wildersaverage": "data length", "movingaverage": "averagetype data length",
    "getmaxvalueoffset": "data length", "getminvalueoffset": "data length", "isascending": "data length", "isdescending": "data length", "hullma": "data length",
    "absvalue": "value", "max": "value1 value2", "min": "value1 value2", "sqrt": "value", "sqr": "value", "log": "number", "lg": "number", "exp": "number", "power": "number1 number2",
    "sign": "value", "floor": "value", "ceil": "value", "round": "number numberofdigits", "roundup": "number numberofdigits", "rounddown": "number numberofdigits",
    "sin": "angle", "cos": "angle", "tan": "angle", "atan": "value", "asin": "value", "acos": "value", "isnan": "value", "isinfinite": "value", "if": "condition truevalue falsevalue",
    "truerange": "highprice closeprice lowprice", "crosses": "data1 data2 direction", "between": "data value1 value2", "compoundvalue": "length visibledata historicaldata",
    "getvalue": "data dynamicoffset maxoffset", "highestall": "data", "lowestall": "data", "totalsum": "data", "inertiaall": "data length",
    "secondsfromtime": "fromtime", "secondstilltime": "tilltime", "getdayofweek": "yyyymmdd", "getdayofmonth": "yyyymmdd", "regulartradingstart": "yyyymmdd",
    "regulartradingend": "yyyymmdd", "daysfromdate": "fromdate", "daystilldate": "tilldate", "fundamental": "fundamentaltype symbol period",
    "addorder": "type condition price tradesize tickcolor arrowcolor name"}.items()}
LENGTH = {"average": 12, "sum": 12, "highest": 12, "lowest": 12, "stdev": 12, "lindev": 12, "wma": 9, "inertia": 12, "expaverage": 12, "wildersaverage": 12, "movingaverage": 12,
          "getmaxvalueoffset": 25, "getminvalueoffset": 25, "isascending": 3, "isdescending": 3, "within": 1}
BARS = ("barnumber", "getyyyymmdd", "getday", "getweek", "getmonth", "getyear", "getlastday", "getlastweek", "getlastmonth", "getlastyear", "gettime", "getaggregationperiod", "ticksize",
        "tickvalue", "getsymbol", "getunderlyingsymbol", "getsymbolpart", "secondsfromtime", "secondstilltime", "getdayofweek", "getdayofmonth", "regulartradingstart",
        "regulartradingend", "daysfromdate", "daystilldate")
POSITION = {"entryprice": "entry", "getaverageprice": "entry", "getquantity": "qty", "getopenpl": "open", "fpl": "total", "floatingpl": "total", "getnetliq": "worth",
            "gettotalcash": "cash"}
PRICES = {"open": "open", "high": "high", "low": "low", "close": "close", "last": "close", "volume": "volume", "hl2": ("high", "low"), "hlc3": ("high", "low", "close"),
          "ohlc4": ("open", "high", "low", "close"), "vwap": "vwap"}
ABSENT = {"imp_volatility": "implied volatility", "open_interest": "open interest", "tick_count": "the number of ticks", "bid": "bid prices", "ask": "ask prices",
          "hasearnings": "earnings dates", "hasdividend": "dividend dates", "geteventoffset": "a calendar of events", "random": "random numbers",
          "impvolatility": "implied volatility", "getactualearnings": "earnings", "getestimatedearnings": "earnings", "delta": "option values", "optionprice": "option values",
          "gettotaltradingpnl": "GetTotalTradingPnL, which the language does not have"}
SAID = ("concat", "astext", "asdollars", "asprice", "aspercent", "getcolor", "createcolor", "color", "globalcolor", "getstrike")
SLIPS = {"stddev": "stdev", "standarddev": "stdev", "ema": "expaverage", "sma": "average", "abs": "absvalue", "expavg": "expaverage", "crossesabove": "crosses"}      # what an author wrote for it


def studies() -> dict:
    if not STUDIES:
        for s in Reader((Path(__file__).resolve().parent / "thinkscript_studies.txt").read_text(encoding="utf-8")).program():
            STUDIES[s[1]] = s[2]
    return STUDIES


STUDIES: dict = {}


class Scope:
    def __init__(self, prefix, scripts):
        self.prefix, self.scripts, self.vars, self.inputs, self.given, self.plots, self.hidden, self.enums = prefix, scripts, {}, [], {}, [], 0, {}


class Program:
    """a strategy: `orders` what it orders, `flat` every value it needs by name, `skipped` what could not be read"""

    def __init__(self, text: str, sets: dict | None = None):
        import sys
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
        r = Reader(text)
        said = r.program()
        self.skipped, self.flat, self.instances, self.slips = r.skipped, {}, {}, []
        self.main, self.raw_orders = Scope("", {}), []
        self.gather(said, None, self.main.vars, self.main)
        for k, v in (sets or {}).items():
            n = next((x for x in self.main.inputs if plain(x) == plain(k)), None)
            if n is None:
                raise Refused(f"the input {k}, which this strategy does not have")
            v = v.lower()
            if n in self.main.enums:
                self.main.vars[n] = ("num", float(self.main.enums[n].index(v)))
            else:
                self.main.vars[n] = Reader(v).expression()
        self.orders = [self.order(c, a) for c, a in self.raw_orders]
        opening = [repr(o["raw_size"]) for o in self.orders if o["opens"]]
        for o in self.orders:
            o["whole"] = o["raw_size"] is None or repr(o["raw_size"]) in opening

    # reading the statements into one expression for every name
    def gather(self, said, when, env, scope):
        for s in said:
            if s[0] == "input":
                scope.inputs.append(s[1])
                env[s[1]] = s[2]
                if s[2][0] == "enum":       # the number of the name chosen, from 0
                    scope.enums[s[1]] = s[2][1]
                    env[s[1]] = ("num", float(s[2][1].index(s[2][2])))
            elif s[0] == "set":
                if s[3] and s[1] not in scope.plots:
                    scope.plots.append(s[1])
                if s[2] is not None and s[2][0] == "enum":        # a value that is one of these names: their numbers, the default one is 0
                    scope.enums[s[1]] = [s[2][2], *(x for x in s[2][1] if x != s[2][2])]
                    env.setdefault(s[1], None)
                elif s[2] is not None and s[3] and env.get(s[1]) is not None:
                    self.slips.append(f"{s[1]}: the plot has the name of a value")
                elif s[2] is not None:
                    env[s[1]] = s[2]
                else:
                    env.setdefault(s[1], None)
            elif s[0] == "script":
                scope.scripts[s[1]] = s[2]
            elif s[0] == "order":
                if scope is self.main:
                    self.raw_orders.append((when, s[1]))
            elif s[0] == "if":
                self.divided(s[1], s[2], s[3], when, env, scope)
            elif s[0] == "switch":
                rest = next((b for k, b in s[2] if k is None), [])
                for label, body in reversed([x for x in s[2] if x[0] is not None]):
                    own = s[1][0] == "id" and s[1][1] in scope.enums
                    rest = [("if", ("bin", "==", s[1], ("dot", s[1], label) if own else ("str", label)), body, rest)]
                self.gather(rest, when, env, scope)

    def divided(self, c, then, other, when, env, scope):
        scope.hidden += 1
        n = f"$when{scope.hidden}"
        scope.vars[n] = c
        c, a, b = ("id", n), dict(env), dict(env)
        self.gather(then, c if when is None else ("bin", "and", when, c), a, scope)
        self.gather(other, ("un", "!", c) if when is None else ("bin", "and", when, ("un", "!", c)), b, scope)
        for k in {**a, **b}:
            if a.get(k) is not env.get(k) or b.get(k) is not env.get(k):
                env[k] = ("if", c, a.get(k) or ("num", nan), b.get(k) or ("num", nan))

    # the expression of a name, every name in it resolved
    def need(self, scope, name):
        n = scope.prefix + name
        if n not in self.flat:
            self.flat[n] = ("num", nan)
            e = scope.given.get(name)
            self.flat[n] = e if e is not None else self.resolve(scope.vars[name] or ("num", nan), scope)
        return ("var", n)

    def match(self, args, names, what):
        out, k = {}, 0
        for n, e in args:
            if n is None:
                if k >= len(names):
                    raise Refused(f"{what} with {len(args)} values")
                n = names[k]
            elif n not in names:
                raise Refused(f"{what} with a value called {n}")
            k += 1
            out[n] = e
        return out

    def order(self, when, args):
        a = self.match(args, SIGNATURE["addorder"], "AddOrder")
        kind = a.get("type", ("dot", ("id", "ordertype"), "buy_auto"))
        own = {"sell_short": "sell_to_open", "buy_to_cover": "buy_to_close", "sell_short_auto": "sell_auto", "buy_long_auto": "buy_auto"}
        if kind[0] == "dot" and kind[2] in own:
            self.slips.append(f"{kind[2]}: {own[kind[2]]}")
            kind = ("dot", kind[1], own[kind[2]])
        if kind[0] != "dot" or not re.fullmatch(r"(buy|sell)_(auto|to_open|to_close)", kind[2]):
            raise Refused(f"an order of the type {kind[-1]}")
        if "condition" not in a:
            raise Refused("an order without a condition")
        c = a["condition"] if when is None else ("bin", "and", when, a["condition"])
        side, _, way = kind[2].partition("_")
        size = a.get("tradesize")
        return {"side": 1 if side == "buy" else -1, "way": way, "opens": way != "to_close", "when": self.resolve(c, self.main), "raw_size": size,
                "size": None if size is None else self.resolve(size, self.main), "price": self.resolve(a["price"], self.main) if "price" in a else None}

    def instance(self, name, args, scope, place):
        """a study or a script of the file with these values: the scope of its names"""
        body = scope.scripts.get(name) or studies().get(name)
        probe = Scope("", {})
        self.gather([s for s in body if s[0] == "input"], None, {}, probe)
        names = [plain(n) for n in probe.inputs]
        if name not in scope.scripts and args and args[0][0] is None and args[0][1][0] == "id" and args[0][1][1] in PRICES and names and first(body)[0] == "num":
            self.slips.append(f"{name}: a price before the lengths")        # RSI(close, 14)
            args = ([("price", args[0][1])] if "price" in names else []) + [(k or names[i], e) for i, (k, e) in enumerate(args[1:])]
        given = {k: self.resolve(e, scope, place) for k, e in self.match(args, names, name).items()}
        for n in probe.inputs:
            e = given.get(plain(n))
            if n in probe.enums and e is not None and e[0] == "str":
                if e[1] not in probe.enums[n]:
                    raise Refused(f"the value {e[1]} of {n}")
                given[plain(n)] = ("num", float(probe.enums[n].index(e[1])))
        key = name + repr(sorted(given.items())) + (scope.prefix if name in scope.scripts else "")
        if any(holds(e, "loc") for e in given.values()):
            raise Refused(f"{name} worked out inside a fold")
        if key not in self.instances:
            s = Scope(f"{name}#{len(self.instances) + 1}.", dict(scope.scripts))
            self.instances[key] = s
            self.gather(body, None, s.vars, s)
            s.given = {n: given[plain(n)] for n in s.inputs if plain(n) in given}
        return self.instances[key]

    def plot(self, name, args, which, scope, place):
        s = self.instance(name, args, scope, place)
        if which is None:
            if not s.plots:
                raise Refused(f"{name}, which plots nothing")
            return self.need(s, s.plots[0])
        n = next((x for x in [*s.plots, *s.vars] if plain(x) == plain(which)), None)
        if n is None:
            raise Refused(f"the value {which} of {name}")
        return self.need(s, n)

    def resolve(self, e, scope, place=()):
        go = lambda x: self.resolve(x, scope, place)  # noqa: E731
        k = e[0]
        if k in ("num", "str"):
            return e
        if k == "id":
            n = e[1]
            if n in place:
                return ("loc", n)
            if n in scope.vars and (n in scope.given or scope.vars[n] != ("id", n)):      # `input high = high` is the price
                return self.need(scope, n)
            if n in ("yes", "true", "no", "false"):
                return ("num", float(n in ("yes", "true")))
            return self.function(n, [], None, scope, place)
        if k == "bin":
            for a, b in ((e[2], e[3]), (e[3], e[2])):       # mode == "Reversal"
                if a[0] == "id" and a[1] in scope.enums and b[0] == "str":
                    return ("bin", e[1], go(a), go(("dot", a, b[1])))
            return ("bin", e[1], go(e[2]), go(e[3]))
        if k == "un":
            return ("each", "neg" if e[1] == "-" else "not", go(e[2]))
        if k == "if":
            return ("each", "if", go(e[1]), go(e[2]), go(e[3]))
        if k == "back":
            return ("back", go(e[1]), go(e[2]))
        if k == "cross":
            return crossing(go(e[2]), go(e[3]), e[1])
        if k == "fold":
            _, n, lo, hi, acc, init, while_, do = e
            inner = (*place, n, *([acc] if acc else []))
            more = lambda x: self.resolve(x, scope, inner)  # noqa: E731
            return ("fold", n, go(lo), go(hi), acc or "$", go(init), more(while_) if while_ else None, more(do))
        if k == "dot":
            base, n = e[1], e[2]
            if base[0] == "id" and base[1] in scope.enums:
                if n not in scope.enums[base[1]]:
                    return ("absent", f"the value {n} of {base[1]}")
                return ("num", float(scope.enums[base[1]].index(n)))
            if base[0] == "id" and base[1] in scope.vars:
                raw = scope.vars[base[1]]
                if raw is not None and raw[0] == "call":
                    return go(("call", raw[1], raw[2], n))
                return ("str", n)
            if base[0] == "id":
                b = base[1]
                if b == "double":
                    return ("num", {"nan": nan, "pi": math.pi, "e": math.e, "positive_infinity": math.inf, "negative_infinity": -math.inf}.get(n, nan))
                if b == "aggregationperiod":
                    if n.upper() not in PERIODS:
                        raise Refused(f"the period {n}")
                    return ("num", PERIODS[n.upper()] * 1000.0)
                if b in ("averagetype", "crossingdirection", "pricetype", "fundamentaltype", "ordertype"):
                    return ("str", n)
                if b in ("color", "curve", "paintingstrategy", "sound", "alert", "location"):
                    return ("num", nan)
                return self.function(b, [], n, scope, place)
            raise Refused(f"the value .{n} of an expression")
        if k == "call":
            return self.function(e[1], e[2], e[3], scope, place)
        raise Refused(k)

    def function(self, n, args, which, scope, place):
        """what is not there is refused where the strategy comes to ask for it: a branch its settings leave out may name it"""
        try:
            return self.called(n, args, which, scope, place)
        except Refused as e:
            return ("absent", str(e))

    def called(self, n, args, which, scope, place):
        go = lambda x: self.resolve(x, scope, place)  # noqa: E731
        if n in SLIPS and n not in scope.scripts:
            self.slips.append(f"{n}: {SLIPS[n]}")
            n = SLIPS[n]
        if n in scope.scripts:
            return self.plot(n, args, which, scope, place)
        if n in PRICES and (n != "vwap" or which is None and all(k in (None, "symbol", "period", "pricetype") for k, _ in args)):
            a = {k: go(v) for k, v in self.match(args, ("symbol", "period", "pricetype"), n).items()}
            return price(n, a.get("symbol"), a.get("period"))
        if n in POSITION and which is None:
            return ("pos", POSITION[n])
        if n in ABSENT:
            raise Refused(ABSENT[n])
        if n in SAID:
            return ("str", "")
        if n in BARS:
            a = {k: go(v) for k, v in self.match(args, SIGNATURE.get(n, ()), n).items()} if n in SIGNATURE else {}
            return ("bar", n, *a.values())
        if n not in SIGNATURE or n == "addorder":
            if n in studies():
                return self.plot(n, args, which, scope, place)
            raise Refused(f"the function {n}" if args else f"the name {n}")
        a = {k: go(v) for k, v in self.match(args, SIGNATURE[n], n).items()}
        v = list(a.values())
        if n == "fundamental":
            kind = a["fundamentaltype"]
            if kind[0] != "str" or kind[1] not in PRICES:
                raise Refused(f"company figures ({kind[1]})")
            return price(kind[1], a.get("symbol"), a.get("period"))
        if n == "truerange":
            c = ("back", a["closeprice"], ("num", 1.0))
            return ("bin", "-", ("each", "max", a["highprice"], c), ("each", "min", a["lowprice"], c))
        if n == "crosses":
            d = a.get("direction", ("str", "any"))
            return crossing(a["data1"], a["data2"], d[1]) if d[0] == "str" else ("each", "if", ("bin", "==", d, ("str", "above")), crossing(v[0], v[1], "above"), crossing(v[0], v[1], "below"))
        if n == "between":
            return ("bin", "and", ("bin", ">=", v[0], v[1]), ("bin", "<=", v[0], v[2]))
        if n == "compoundvalue":
            return ("begin", a.get("length", ("num", 1.0)), a["visibledata"], a.get("historicaldata", a["visibledata"]))
        if n == "getvalue":
            return ("back", a["data"], a["dynamicoffset"])
        if n in ("highestall", "lowestall", "totalsum"):
            return ("all", n, a["data"])
        if n == "inertiaall":
            if "length" not in a:
                raise Refused("a straight line through the whole chart (InertiaAll)")
            return ("win", "inertia", v[0], v[1])
        if n in LENGTH:
            size = a.get("length", ("num", float(LENGTH[n])))
            if n in ("expaverage", "wildersaverage"):
                return ("ema", n, a["data"], size)
            if n == "movingaverage":
                return ("ma", a.get("averagetype", ("str", "simple")), a["data"], size)
            if n in ("isascending", "isdescending"):       # its average is above the one of the bar before
                m = ("win", "average", a["data"], size)
                return ("bin", ">" if n == "isascending" else "<", m, ("back", m, ("num", 1.0)))
            return ("win", n, a["data"], size)
        return ("each", n, *v)


def first(body):
    return next((s[2] for s in body if s[0] == "input"), ("",))


def price(name, symbol, period):
    f = PRICES[name]
    if isinstance(f, str):
        return ("px", f, symbol, period)
    s = ("px", f[0], symbol, period)
    for x in f[1:]:
        s = ("bin", "+", s, ("px", x, symbol, period))
    return ("bin", "/", s, ("num", float(len(f))))


def crossing(a, b, way):
    one = ("num", 1.0)
    up = ("bin", "and", ("bin", ">", a, b), ("bin", "<=", ("back", a, one), ("back", b, one)))
    down = ("bin", "and", ("bin", "<", a, b), ("bin", ">=", ("back", a, one), ("back", b, one)))
    return up if way == "above" else down if way == "below" else ("bin", "or", up, down)


def holds(e, kind):
    return isinstance(e, tuple) and bool(e) and (e[0] == kind or any(holds(x, kind) for x in e[1:]))


def named(e, out):
    if isinstance(e, tuple) and e:
        if e[0] == "var":
            out.add(e[1])
        else:
            for x in e[1:]:
                named(x, out)
    return out


# ---- working it out -----------------------------------------------------------------------------------------------------------------
class Broker:
    """[NEXT-OPEN] [ONE-ENTRY]: what is ordered, filled and held"""
    START = 100000.0

    def __init__(self, chart):
        px = chart.px
        self.t, self.span, self.o, self.h, self.l, self.c = chart.t.tolist(), chart.seconds, *(px[k].tolist() for k in ("open", "high", "low", "close"))
        self.n, self.due, self.fills, self.qty, self.entry, self.done, self.seq = chart.n, [], [], 0.0, nan, 0.0, 0
        self.better, self.unsized, self.signals, self.sizeless = [], 0, 0, False

    def open(self, i):
        return self.qty * (self.c[i] - self.entry) if self.qty else 0.0

    def total(self, i):
        return self.done + self.open(i)

    def worth(self, i):
        return self.START + self.total(i)

    def cash(self, i):
        return self.START + self.done - (self.qty * self.entry if self.qty else 0.0)

    def order(self, i, spec, asked, size):
        """at the end of bar i (bars the condition reads ahead included) order `spec` is to be filled"""
        self.signals += 1
        b = i + 1 if spec["rests"] else i + spec["later"] + 1
        if b < self.n:
            self.seq += 1
            self.due.append((b, spec["rests"], self.seq, spec, asked, size, spec["at_close"] and not spec["ahead"]))

    def upto(self, i):
        while self.due:
            b = min(x[0] for x in self.due)
            if b > i:
                return
            now = sorted((x for x in self.due if x[0] == b), key=lambda x: x[1:3])
            self.due = [x for x in self.due if x[0] != b]
            for x in [x for x in now if not self.fill(*x)]:      # an opening order the other side's close makes room for
                self.fill(*x)

    def fill(self, b, rests, seq, spec, asked, size, at_close):
        side, held = spec["side"], self.qty
        if spec["way"] == "to_close" and held * side >= 0:
            return True
        if spec["way"] == "to_open" and held * side < 0:
            return False
        if held * side > 0:
            return True
        p = self.c[b] if at_close else self.o[b]
        if rests and asked == asked:
            if self.l[b] <= asked <= self.h[b]:
                p = asked
            elif b + 1 < self.n:      # the price was not there
                self.due.append((b + 1, False, seq, spec, asked, size, False))
                return True
        if size is not None and not (size == size and abs(size) > 0 and abs(size) != math.inf) and spec["opens"]:
            self.unsized += 1
            return True
        size = 100.0 if size is None else abs(size) if size == size and abs(size) > 0 else abs(held)
        out = 0.0
        if held * side < 0:
            out = abs(held) if spec["whole"] or spec["opens"] else min(size, abs(held))
            self.done += out * (p - self.entry) * (1 if held > 0 else -1)
        units = out + (size if spec["opens"] else 0.0)
        if not units:
            return True
        self.qty = held + side * units
        if abs(self.qty) < 1e-12 * max(units, 1.0):
            self.qty = 0.0
        self.entry = nan if not self.qty else p if spec["opens"] else self.entry
        self.fills.append([self.t[b] * 1000 + (self.span * 1000 - 1 if at_close else 0), side * units, p])
        if asked is not None and asked == asked and asked > 0:
            self.better.append(side * (p - asked) / asked * 1e4)
        return True


class Run:
    """a program on one chart"""

    def __init__(self, program, chart):
        self.p, self.chart, self.val, self.var, self.made, self.leads, self.others = program, chart, {}, {}, {}, {}, {}
        self.groups, self.late, self.order = self.grouped()

    def grouped(self):
        """the names that refer to each other in a circle, and those that hang on the position"""
        flat, deps, order, low, num, stack, of = self.p.flat, {}, [], {}, {}, [], {}

        def walk(n):
            num[n] = low[n] = len(num)
            stack.append(n)
            deps[n] = named(flat[n], set())
            for m in deps[n]:
                if m not in num:
                    walk(m)
                    low[n] = min(low[n], low[m])
                elif m not in of:
                    low[n] = min(low[n], num[m])
            if low[n] == num[n]:
                g = []
                while True:
                    m = stack.pop()
                    of[m] = g
                    g.append(m)
                    if m == n:
                        break
                order.append(g)
        for n in list(flat):
            if n not in num:
                walk(n)
        late = set()
        for g in order:
            if any(holds(flat[n], "pos") or deps[n] & late for n in g):
                late.update(g)
        return {n: tuple(g) if len(g) > 1 or n in deps[n] else () for n, g in of.items()}, late, order

    # values of every bar at once
    def const(self, x):
        return V(k=x if isinstance(x, str) else float(x))

    def spread(self, v):
        """a constant as a row"""
        return v if v.k is None else V(np.full(self.chart.n, v.k if not isinstance(v.k, str) else nan))

    def flatten(self, v):
        """a larger period's value as the chart's bars see it"""
        if v.k is not None or v.grid is None:
            return v
        return V(v.live, off=int(np.searchsorted(v.grid.g, v.off)))

    def each(self, f, *vs):
        if all(v.k is not None for v in vs):
            if any(isinstance(v.k, str) for v in vs):
                raise Refused("a sum with text")
            with np.errstate(all="ignore"):
                return self.const(float(f(*(np.float64(v.k) for v in vs))))
        if any(isinstance(v.k, str) for v in vs):
            raise Refused("a sum with text")
        grids = {v.grid.key if v.grid else 0 for v in vs if v.k is None}
        if len(grids) > 1:
            vs = [self.flatten(v) for v in vs]
        grid = next((v.grid for v in vs if v.k is None), None)
        with np.errstate(all="ignore"):
            full = f(*(v.full if v.k is None else np.float64(v.k) for v in vs))
            live = full if grid is None else f(*(v.live if v.k is None else np.float64(v.k) for v in vs))
        return V(full, live, grid, max(v.off for v in vs))

    def same(self, op, a, b):
        x, y = a.k, b.k
        if not isinstance(x, str) or not isinstance(y, str):
            return self.const(op == "!=")
        if "$symbol" in (x, y):
            return self.const((plain(y if x == "$symbol" else x).lstrip("/$").split(":")[0].upper() in self.names()) == (op == "=="))
        return self.const((plain(x) == plain(y)) == (op == "=="))

    def names(self):
        from quantrolean_shims.bars import MARKET_NAMES
        return {self.chart.symbol.upper(), *(x.split("=")[0].lstrip("^") for x in MARKET_NAMES.get(self.chart.symbol, "").split())}

    def length(self, e):
        v = self.ev(e)
        if v.k is None:
            x = v.live[v.off:] if v.grid is None else v.live
            x = x[~np.isnan(x)]
            if not len(x) or x.min() != x.max():
                raise Refused("a length that changes from bar to bar")
            return max(int(x[0]), 1)
        if isinstance(v.k, str) or v.k != v.k:
            raise Refused("a length that is no number")
        return max(int(v.k + 1e-9), 1)

    def ma(self, e):
        """MovingAverage with its type known"""
        if id(e) not in self.made:
            kind = self.ev(e[1]).k
            a, n = e[2], e[3]
            if kind == "hull":
                k = self.length(n)
                new = ("win", "wma", ("bin", "-", ("bin", "*", ("num", 2.0), ("win", "wma", a, ("num", float(max(k // 2, 1))))), ("win", "wma", a, n)), ("num", float(round(math.sqrt(k)))))
            elif kind in ("exponential", "wilders"):
                new = ("ema", "expaverage" if kind == "exponential" else "wildersaverage", a, n)
            elif kind in ("simple", "weighted"):
                new = ("win", "average" if kind == "simple" else "wma", a, n)
            else:
                raise Refused(f"an average of the type {kind}")
            self.made[id(e)] = new
        return self.made[id(e)]

    def ev(self, e, place=None):
        if e[0] == "num" or e[0] == "str":
            return self.const(e[1])
        if e[0] == "loc":
            return place[e[1]]
        if e[0] == "var":
            return self.value(e[1])
        if place is not None and holds(e, "loc"):
            return self.work(e, place)
        v = self.val.get(id(e))
        if v is None:
            v = self.val[id(e)] = self.work(e, place)
        return v

    def value(self, n):
        if n not in self.var:
            if n in self.late:
                raise Refused("a value of the position where none is at hand")
            g = self.groups[n]
            if g:
                Loop(self, g).circle()
            else:
                self.var[n] = self.ev(self.p.flat[n])
        return self.var[n]

    def work(self, e, place):
        k = e[0]
        go = lambda x: self.ev(x, place)  # noqa: E731
        if k == "absent":
            raise Refused(e[1])
        if k == "bin":
            a = go(e[2])
            if e[1] in ("and", "or") and a.k is not None and not isinstance(a.k, str) and (a.k == 0 if e[1] == "and" else a.k == a.k and a.k != 0):
                return self.const(e[1] == "or")
            b = go(e[3])
            if e[1] in ("==", "!=") and (isinstance(a.k, str) or isinstance(b.k, str)):
                return self.same(e[1], a, b)
            return self.each(BIN[e[1]], a, b)
        if k == "each":
            if e[1] == "if":
                c = go(e[2])
                if c.k is not None and not isinstance(c.k, str) and c.k == c.k:
                    return go(e[3] if c.k else e[4])
                a, b = go(e[3]), go(e[4])
                if isinstance(a.k, str) or isinstance(b.k, str):
                    raise Refused("text that changes from bar to bar")
                return self.each(chosen, c, a, b)
            return self.each(EACH[e[1]], *map(go, e[2:]))
        if k == "px":
            return self.price(e)
        if k == "back":
            return self.back(go(e[1]), go(e[2]))
        if k == "win":
            return self.window(e[1], self.spread(go(e[2])), self.length(e[3]) if not holds(e[3], "loc") else int(go(e[3]).k))
        if k == "ema":
            return self.smooth(self.spread(go(e[2])), e[1], self.length(e[3]))
        if k == "ma":
            return self.ev(self.ma(e), place)
        if k == "begin":
            n, a, b = self.length(e[1]), go(e[2]), go(e[3])
            off = max(a.off, b.off)
            a = self.spread(a) if b.k is not None else a
            r, old = (self.each(lambda *x, q=q: np.array(np.broadcast_arrays(*x)[q], float), a, b) for q in (0, 1))
            full = np.where(np.arange(len(r.full)) < off + n, old.full, r.full)
            return V(full, None if r.grid is None else np.where(r.grid.g < off + n, old.live, r.live), r.grid, off)
        if k == "all":
            v = self.flatten(self.spread(go(e[2])))
            a = np.nan_to_num(v.full).cumsum() if e[1] == "totalsum" else (np.fmax if e[1] == "highestall" else np.fmin).accumulate(v.full)
            return V(a, off=v.off)
        if k == "bar":
            return self.bar(e[1], [self.flatten(go(x)) for x in e[2:]])
        if k == "fold":
            return self.fold(e, place)
        if k == "pos":
            raise Refused("a value of the position where none is at hand")
        raise Refused(k)

    def price(self, e):
        _, field, symbol, period = e
        c = self.chart
        if symbol is not None:
            s = self.ev(symbol).k
            if not isinstance(s, str):
                raise Refused("a market that is no name")
            if s != "$symbol" and s and plain(s).lstrip("/$").split(":")[0].upper() not in self.names():
                c = self.market(s)
        if period is not None:
            q = self.ev(period).k
            if isinstance(q, str):
                w = re.sub(r"\s+", " ", q.strip()).upper()
                q = {"1 MIN": 60, "2 MIN": 120, "3 MIN": 180, "5 MIN": 300, "10 MIN": 600, "15 MIN": 900, "20 MIN": 1200, "30 MIN": 1800, "1 HOUR": 3600, "2 HOURS": 7200,
                     "4 HOURS": 14400, "1 DAY": 86400}.get(w) or PERIODS.get(w.replace(" ", "_"), 0)
            elif q is None or q != q:
                raise Refused("a period that changes from bar to bar")
            else:
                q /= 1000
            if not q or q < c.seconds:
                raise Refused(f"a period of {q / 60:g} minutes on a chart of {c.seconds / 60:g}" if q else "a period of no length")
            if q > c.seconds:
                g = c.grid(int(q))
                if field == "vwap":
                    v = np.nan_to_num(c.px["volume"])
                    first = np.flatnonzero(np.concatenate([[True], np.diff(g.g) != 0]))
                    s, w = (np.cumsum(x) for x in ((c.px["high"] + c.px["low"] + c.px["close"]) / 3 * v, v))
                    s, w = (x - np.concatenate([[0.0], x])[first][g.g] for x in (s, w))
                    live = np.where(w > 0, s / np.where(w > 0, w, 1), nan)
                    return V(live[np.concatenate([first[1:], [c.n]]) - 1], live, g)
                return V(*g.px[field], g)
        if field == "vwap":
            return V((c.px["high"] + c.px["low"] + c.px["close"]) / 3)
        return V(c.px[field])

    def market(self, s):
        s = plain(s).lstrip("/$").split(":")[0].upper()
        if s not in self.others:
            got = self.chart.other(s) if self.chart.other else None
            if got is None:
                raise Refused(f"prices of {s}")
            t, px = got
            i = np.searchsorted(t, self.chart.t, "right") - 1
            rows = [np.where(i >= 0, px[k][np.maximum(i, 0)], nan) for k in ("open", "high", "low", "close", "volume")]
            c = Chart(self.chart.t, *rows, self.chart.seconds, s, self.chart.tick)
            c.day, c.dates, c.local = self.chart.day, self.chart.dates, self.chart.local
            self.others[s] = c
        return self.others[s]

    def back(self, a, k):
        if a.k is not None:
            return a
        if k.k is not None:
            if isinstance(k.k, str) or k.k != k.k:
                raise Refused("a bar whose number is no number")
            k = int(round(k.k))
            if k < 0:
                if a.grid is not None:
                    raise Refused("the next bar of a larger period")
            full = shifted(a.full, k)
            if a.grid is None:
                return V(full, off=a.off + max(k, 0))
            g = a.grid.g - k
            return V(full, a.live if not k else np.where(g >= 0, a.full[np.maximum(g, 0)], nan), a.grid, a.off + k)
        a, k = self.flatten(a), self.flatten(k)
        i = np.arange(self.chart.n)
        with np.errstate(all="ignore"):
            j = i - np.where(np.isnan(k.full), len(i) * 2, np.round(k.full))
        if (j > i).any():
            raise Refused("a bar ahead whose number changes")
        ok = j >= 0
        return V(np.where(ok, a.full[np.where(ok, j, 0).astype(np.int64)], nan), off=max(a.off, k.off))

    def window(self, name, v, n):
        if name in ("getmaxvalueoffset", "getminvalueoffset"):
            best = self.window("highest" if "max" in name else "lowest", v, n)
            out = None
            for k in range(n - 1, -1, -1):
                hit = self.each(BIN["=="], self.back(v, self.const(k)), best)
                out = self.each(lambda h, o, k=k: np.where(h == 1, float(k), o), hit, out if out is not None else self.const(nan))
            return V(out.full, out.live, out.grid, v.off + n - 1)
        off = v.off + n - 1
        full = rolling(name, v.full, n)
        if name in ("highest", "lowest", "within"):
            full[:min(off, len(full))] = nan
        if v.grid is None:
            return V(full, off=off)
        live, g = np.full(self.chart.n, nan), v.grid.g
        rows = np.flatnonzero(g >= off)
        if len(rows):
            old = np.lib.stride_tricks.sliding_window_view(v.full, n - 1) if n > 1 else None
            for i in range(0, len(rows), 8192):
                r = rows[i:i + 8192]
                m = v.live[r][:, None] if old is None else np.concatenate([old[g[r] - n + 1], v.live[r][:, None]], axis=1)
                live[r] = WINDOW[name](m)
        return V(full, live, v.grid, off)

    def smooth(self, v, kind, n):
        alpha, first = (2.0 / (n + 1), 1) if kind == "expaverage" else (1.0 / n, n)
        a = v.full.copy()
        a[:v.off] = nan
        full = smoothed(a, alpha, first)
        if v.grid is None:
            return V(full, off=v.off + first - 1)
        before = pd.Series(shifted(full, 1)).ffill().to_numpy()[v.grid.g]
        live = before + alpha * (v.live - before)
        at = np.flatnonzero(~np.isnan(full))
        if len(at):       # the bar it begins with
            b = v.grid.g == at[0]
            live[b] = v.live[b] if first == 1 else (np.nansum(a[max(at[0] - first + 1, 0):at[0]]) + v.live[b]) / first
        return V(full, live, v.grid, v.off + first - 1)

    def bar(self, n, a):
        c = self.chart
        d = c.dates
        if n in ("getaggregationperiod", "ticksize", "tickvalue"):
            return self.const(c.seconds * 1000.0 if n[0] == "g" else c.tick)
        if n in ("getsymbol", "getunderlyingsymbol", "getsymbolpart"):
            return self.const("$symbol")
        if n in ("secondsfromtime", "secondstilltime"):
            if c.seconds >= 86400:
                return self.const(0.0)
            s = c.local.hour.to_numpy() * 3600.0 + c.local.minute.to_numpy() * 60.0 + c.local.second.to_numpy()
            way = 1.0 if n == "secondsfromtime" else -1.0
            x = a[0].full if a[0].k is None else a[0].k
            return V(way * (s - (np.floor(x / 100) * 3600 + np.mod(x, 100) * 60)), off=a[0].off)
        if a:       # of a date: year, month and day as one number
            x = np.nan_to_num(self.spread(a[0]).full).astype(np.int64)
            days, at = np.unique(x, return_inverse=True)
            when = pd.DatetimeIndex(pd.to_datetime(pd.Series(days).astype(str), format="%Y%m%d", errors="coerce"))
            if n == "getdayofweek":
                r = when.dayofweek.to_numpy() + 1.0
            elif n == "getdayofmonth":
                r = when.day.to_numpy().astype(float)
            elif n in ("daysfromdate", "daystilldate"):
                r = (when - pd.Timestamp(0)).days.to_numpy().astype(float)
                return V((c.day - r[at]) * (1.0 if n == "daysfromdate" else -1.0), off=a[0].off)
            else:
                hour = pd.Timedelta(hours=9, minutes=30) if n == "regulartradingstart" else pd.Timedelta(hours=16)
                r = (when + hour).tz_localize("America/New_York").tz_convert("UTC").tz_localize(None).as_unit("ms").asi8.astype(float)
            return V(np.where(np.isnat(when.to_numpy()), nan, r)[at], off=a[0].off)
        if n == "barnumber":
            return V(np.arange(1.0, c.n + 1))
        if n == "gettime":
            return V(c.t * 1000.0)
        r = {"yyyymmdd": lambda: d.year * 10000 + d.month * 100 + d.day, "day": lambda: d.dayofyear, "week": lambda: d.isocalendar().week.to_numpy(), "month": lambda: d.month,
             "year": lambda: d.year}[n.replace("getlast", "").replace("get", "")]()
        return V(np.asarray(r, float))

    def fold(self, e, place):
        _, n, lo, hi, acc, init, go, do = e
        lo, hi, s = (self.flatten(self.ev(x, place)) for x in (lo, hi, init))
        a, b = (int(np.nan_to_num(f(v.full[v.off:]))) if v.k is None else int(v.k) for f, v in ((np.nanmin, lo), (np.nanmax, hi)))
        if b - a > 2000:
            raise Refused("a fold of more than 2000 steps")
        on, off = self.const(1.0), 0
        for i in range(a, b):
            p = {**(place or {}), n: self.const(float(i)), acc: s}
            if lo.k is None or hi.k is None:
                on = self.each(lambda x, y, i=i: ((x <= i) & (i < y)).astype(float), lo, hi)
            elif go is not None and i == a:
                on = self.const(1.0)
            if go is not None:
                on = self.each(v_and, on, self.each(EACH["yes"], self.flatten(self.ev(go, p))))
            r = self.flatten(self.ev(do, p))
            off = max(off, r.off if lo.k is None and hi.k is None else 0)
            s = r if on.k == 1.0 else self.each(lambda q, x, y: np.where(q == 1, x, y), on, r, s)
        return s

    # [KNOWN-LATER]
    def ahead(self, e):
        """how many bars ahead an expression reads, and which prices there"""
        if not isinstance(e, tuple) or not e or e[0] in ("num", "str", "loc", "pos"):
            return 0, frozenset()
        if e[0] == "var":
            return self.leads.get(e[1], (0, frozenset()))
        if e[0] == "each" and e[1] == "isnan" and e[2][0] == "back":     # is this the chart's last bar?
            return 0, frozenset()
        if e[0] == "back":
            k, kinds = self.ahead(e[1])
            q = e[2][1] if e[2][0] == "num" else None if holds(e[2], "loc") or self.position(e[2]) else self.ev(e[2]).k
            q = int(q) if q is not None and not isinstance(q, str) and q == q else 0
            if q < 0:
                return k - q, kinds | self.fields(e[1])
            return (max(k - q, 0), kinds if k > q else frozenset())
        parts = [self.ahead(x) for x in e[1:] if isinstance(x, tuple)]
        return max((k for k, _ in parts), default=0), frozenset().union(*(s for _, s in parts))

    def fields(self, e, seen=None):
        seen = set() if seen is None else seen
        if not isinstance(e, tuple) or not e:
            return frozenset()
        if e[0] == "px":
            return frozenset([e[1]])
        if e[0] == "var":
            if e[1] in seen:
                return frozenset()
            seen.add(e[1])
            return self.fields(self.p.flat[e[1]], seen)
        return frozenset().union(*(self.fields(x, seen) for x in e[1:]))

    def position(self, e):
        return holds(e, "pos") or bool(named(e, set()) & self.late)

    def trade(self):
        """the orders, bar by bar; [SIZE-ZERO] sizes that are nothing at this market's price are one unit"""
        b = self.traded()
        if b.unsized and not b.fills:
            for o in self.p.orders:
                o["size"], o["whole"] = ("num", 1.0), True
            b = self.traded()
            b.sizeless = True
        return b

    def traded(self):
        b = Broker(self.chart)
        for g in self.order:
            for _ in range(3 if len(g) > 1 else 1):
                for n in g:
                    self.leads[n] = self.ahead(self.p.flat[n])
        specs = []
        for o in self.p.orders:
            k, kinds = self.ahead(o["when"])
            if o["size"] is not None:
                k = max(k, self.ahead(o["size"])[0])
            pk, pkinds = self.ahead(o["price"]) if o["price"] is not None else (1, frozenset(["open"]))
            nextopen = o["price"] is None or pk == 1 and pkinds == {"open"} and o["price"][0] == "back" and o["price"][1] == ("px", "open", None, None)
            rests = k == 1 and bool(kinds & {"high", "low"}) and not kinds & {"close", "volume"} and pk == 0 and not nextopen
            at_close = o["price"] is not None and o["price"][0] == "back" and o["price"][1] == ("px", "close", None, None) and pk == 1
            specs.append(o | {"ahead": k, "rests": rests, "at_close": at_close, "later": 0 if k == 1 and kinds == {"open"} else k, "asks": not nextopen and not at_close and pk == 0})
        hang = [any(self.position(x) for x in (o["when"], o["size"], o["price"] if o["asks"] else None) if x is not None) for o in specs]
        if any(hang):
            loop = Loop(self, tuple(sorted(self.late)), b)
            loop.orders(specs)
        else:
            rows = []
            for o in specs:
                w = self.flatten(self.spread(self.ev(o["when"])))
                rows.append((w, *(None if x is None else self.flatten(self.spread(self.ev(x))).full for x in (o["price"] if o["asks"] else None, o["size"]))))
            hit = np.zeros(self.chart.n, bool)
            on = []
            for w, _, _ in rows:
                x = (w.full != 0) & ~np.isnan(w.full)
                x[:w.off] = False
                on.append(x)
                hit |= x
            for i in np.flatnonzero(hit):
                b.upto(i)
                for o, x, (_, p, s) in zip(specs, on, rows):
                    if x[i]:
                        b.order(int(i), o, None if p is None else float(p[i]), None if s is None else float(s[i]))
        b.upto(self.chart.n - 1)
        self.specs = specs
        return b


# ---- values that hang on themselves or on the position ------------------------------------------------------------------------------
def s_cmp(op):
    return {"<": lambda a, b: nan if a != a or b != b else float(a < b), ">": lambda a, b: nan if a != a or b != b else float(a > b),
            "<=": lambda a, b: nan if a != a or b != b else float(a <= b), ">=": lambda a, b: nan if a != a or b != b else float(a >= b),
            "==": lambda a, b: nan if a != a or b != b else float(a == b), "!=": lambda a, b: nan if a != a or b != b else float(a != b)}[op]


def s_and(a, b):
    return 0.0 if a == 0 or b == 0 else nan if a != a or b != b else 1.0


def s_or(a, b):
    return 1.0 if a and a == a or b and b == b else nan if a != a or b != b else 0.0


def s_div(a, b):
    return a / b if b else nan


def s_ago(row, i, k, s, now, none=0.0):
    """the value k bars ago of a row that is worked out as far as i - 1"""
    if k != k:
        return nan
    k = int(round(k))
    if k < 0:
        raise Refused("a bar ahead whose number changes")
    return now if k == 0 else row[i - k] if i - k >= s else none


def s_win(name, row, i, n, s, now):
    if i - s + 1 < n:
        return nan
    m = np.array([[*row[i - n + 1:i], now]], float)
    if name in ("getmaxvalueoffset", "getminvalueoffset"):
        x = m[0][::-1]
        return nan if np.isnan(x).all() else float((np.nanargmax if "max" in name else np.nanargmin)(x))
    return float(WINDOW[name](m)[0])


def s_smooth(state, row, i, alpha, first, s, now):
    """the state of a smoothed value after `now`"""
    if i - s + 1 < first:
        return nan
    if i - s + 1 == first:
        return (sum(row[i - first + 1:i]) + now) / first
    old = state[i - 1]
    return now if old != old else old if now != now else old + alpha * (now - old)


def s_total(kind, state, i, s, now):
    old = state[i - 1] if i > s else nan
    if kind == "totalsum":
        return (0.0 if old != old else old) + (0.0 if now != now else now)
    return now if old != old else old if now != now else (max if kind == "highestall" else min)(old, now)


def s_fold(lo, hi, value, step, go):
    k = int(lo) if lo == lo else 0
    end = hi if hi == hi else 0
    if end - k > 100000:
        raise Refused("a fold without an end")
    while k < end and (go is None or go(float(k), value) == 1):
        value = step(float(k), value)
        k += 1
    return value


NAMESPACE = {"nan": nan, "inf": math.inf, "s_and": s_and, "s_or": s_or, "s_div": s_div, "s_ago": s_ago, "s_win": s_win, "s_smooth": s_smooth, "s_total": s_total, "s_fold": s_fold,
             "fmod": lambda a, b: math.fmod(a, b) if b and a == a and b == b else nan, "s_max": lambda a, b: nan if a != a or b != b else a if a > b else b,
             "s_min": lambda a, b: nan if a != a or b != b else a if a < b else b}
NAMESPACE |= {f"c{i}": s_cmp(op) for i, op in enumerate(("<", ">", "<=", ">=", "==", "!="))}
CMP = {op: f"c{i}" for i, op in enumerate(("<", ">", "<=", ">=", "==", "!="))}


class Loop:
    """the names of one circle (or all that hang on the position, with a broker) as one step a bar, written out as Python"""

    def __init__(self, run, names, broker=None):
        self.run, self.names, self.broker = run, set(names), broker
        self.lines, self.rows, self.busy, self.hoists, self.know, self.tests = [], {}, set(), [], {}, 0

    def touches(self, e):
        if not isinstance(e, tuple) or not e:
            return False
        if e[0] == "loc" or e[0] == "var" and e[1] in self.names or e[0] == "pos":
            return True
        return any(self.touches(x) for x in e[1:])

    def row(self, key):
        return self.rows.setdefault(key, len(self.rows))

    def held(self, e):
        """an expression that hangs on neither: worked out before, read bar by bar"""
        if id(e) not in self.know:
            self.hoists.append(self.run.ev(e))
            self.know[id(e)] = len(self.hoists) - 1
        k = self.know[id(e)]
        v = self.hoists[k]
        if v.k is not None:
            return repr(v.k) if not isinstance(v.k, str) else f"'{v.k}'"
        return f"H{k}[j]"

    def member(self, n):
        """the value of a name at this bar: its line is written before the first line that reads it"""
        r = self.row(n)
        if ("done", n) not in self.know:
            if n in self.busy:
                raise Refused(f"{n}, which refers to itself at the same bar")
            self.busy.add(n)
            x = self.write(self.run.p.flat[n])
            self.lines.append(f"v{r} = {x}")
            self.lines.append(f"A{r}[i] = v{r}")
            self.know["done", n] = True
            self.busy.discard(n)
        return f"v{r}"

    def hidden(self, e):
        """an expression as a name of its own, so that its bars can be looked back to"""
        n = ("e", repr(e))
        r = self.row(n)
        if ("done", n) not in self.know:
            self.know["done", n] = True
            x = self.write(e)
            self.lines += [f"v{r} = {x}", f"A{r}[i] = v{r}"]
        return r

    def write(self, e, place=False):
        k = e[0]
        if k == "num":
            return f"({e[1]!r})"
        if k == "loc":
            return "L_" + re.sub(r"\W", "_", e[1])
        if not self.touches(e):
            return self.held(e)
        w = lambda x: self.write(x, place)  # noqa: E731
        if k == "var":
            return self.member(e[1])
        if k == "pos":
            return f"E.{e[1]}" if e[1] in ("entry", "qty") else f"E.{e[1]}(i)"
        if k == "absent":
            raise Refused(e[1])
        if k == "bin":
            a, op = w(e[2]), e[1]
            if op in ("and", "or") and a in ("0.0", "1.0"):       # a switch the settings leave off, or on
                return a if (a == "0.0") == (op == "and") else f"s_{op}({a}, {w(e[3])})"
            b = w(e[3])
            if op in "+-*":
                return f"({a} {op} {b})"
            return f"{CMP.get(op) or {'and': 's_and', 'or': 's_or', '/': 's_div', '%': 'fmod'}[op]}({a}, {b})"
        if k == "each":
            if e[1] == "if" and not self.touches(e[2]):
                c = w(e[2])
                if c in ("0.0", "1.0"):
                    return w(e[3] if c == "1.0" else e[4])
            f, a = e[1], [w(x) for x in e[2:]]
            if f == "if":
                self.tests += 1
                q = f"q{self.tests}"
                return f"(nan if ({q} := {a[0]}) != {q} else {a[1]} if {q} else {a[2]})"
            if f == "neg":
                return f"(-{a[0]})"
            if f == "absvalue":
                return f"abs({a[0]})"
            if f in ("not", "isnan"):
                self.tests += 1
                q = f"q{self.tests}"
                return f"(nan if ({q} := {a[0]}) != {q} else float({q} == 0))" if f == "not" else f"float(({q} := {a[0]}) != {q})"
            if f in ("max", "min"):
                return f"s_{f}({a[0]}, {a[1]})"
            return f"float(EACH['{f}']({', '.join(f'float64({x})' for x in a)}))"
        if k == "back":
            return self.back(e, place)
        if k == "ma":
            return w(self.run.ma(e))
        if place and k in ("win", "ema", "all", "begin"):
            raise Refused("an average worked out inside a fold")
        if k == "win":
            r = self.hidden(e[2])
            return f"s_win('{e[1]}', A{r}, i, {self.run.length(e[3])}, s, v{r})"
        if k in ("ema", "all"):
            r, q = self.hidden(e[2]), self.row(("s", repr(e)))
            if ("done", q) not in self.know:
                self.know["done", q] = True
                if k == "all":
                    self.lines.append(f"v{q} = s_total('{e[1]}', A{q}, i, s, v{r})")
                else:
                    n = self.run.length(e[3])
                    alpha, first = (2.0 / (n + 1), 1) if e[1] == "expaverage" else (1.0 / n, n)
                    self.lines.append(f"v{q} = s_smooth(A{q}, A{r}, i, {alpha!r}, {first}, s, v{r})")
                self.lines.append(f"A{q}[i] = v{q}")
            return f"v{q}"
        if k == "begin":
            return f"({w(e[3])} if i - s < {self.run.length(e[1])} else {w(e[2])})"
        if k == "fold":
            _, n, lo, hi, acc, init, go, do = e
            names = ", ".join("L_" + re.sub(r"\W", "_", x) for x in (n, acc))
            inner = self.write(go, True) if go is not None else None
            return f"s_fold({w(lo)}, {w(hi)}, {w(init)}, lambda {names}: {self.write(do, True)}, {f'lambda {names}: {inner}' if inner else None})"
        if k == "bar":
            raise Refused(f"{e[1]} of a value that changes with the strategy")
        raise Refused(k)

    def back(self, e, place):
        a, k = e[1], e[2]
        fixed = None
        if not self.touches(k):
            v = self.run.ev(k)
            if v.k is not None and v.k == v.k and not isinstance(v.k, str):
                fixed = int(round(v.k))
        if fixed is not None and fixed < 0:
            raise Refused("a bar ahead of a value that hangs on the strategy")
        if fixed == 0:
            return self.write(a, place)
        if not self.touches(a):       # the number of the bar hangs on the strategy
            now = self.held(a)
            if self.hoists[self.know[id(a)]].k is not None:
                return now
            return f"s_ago(F{self.know[id(a)]}, i, {self.write(k, place)}, 0, {now}, nan)"
        if a[0] == "var":
            r = self.row(a[1])
            now = self.member(a[1]) if fixed is None else None
        else:
            if holds(a, "loc"):
                raise Refused("an earlier value of what a fold works out")
            if fixed is None or a[0] == "back":
                r = self.hidden(a)
                now = f"v{r}"
            else:
                r, now = self.later(a), None
        if fixed is not None:
            return f"(A{r}[i - {fixed}] if i - {fixed} >= s else 0.0)"
        return f"s_ago(A{r}, i, {self.write(k, place)}, s, {now})"

    def later(self, e):
        """an expression whose earlier values alone are read: its line may follow"""
        n = ("e", repr(e))
        r = self.row(n)
        self.know.setdefault("later", []).append((n, e))
        return r

    def finish(self):
        """the lines of all that is only looked back to"""
        while True:
            more = [n for n in list(self.rows) if isinstance(n, str) and n in self.names and ("done", n) not in self.know]
            rest = [(n, e) for n, e in self.know.get("later", []) if ("done", n) not in self.know]
            if not more and not rest:
                return
            for n in more:
                self.member(n)
            for n, e in rest:
                self.hidden(e)

    def built(self, head, tail=()):
        text = [f"def step({head}):"] + [f"    {x}" for x in self.lines] + [f"    {x}" for x in tail]
        space = dict(NAMESPACE) | {"EACH": EACH, "float64": np.float64}
        return text, space

    def circle(self):
        """a circle of values: every name's row, put where the others find it"""
        for n in sorted(self.names):
            self.row(n)
        self.finish()
        run = self.run
        vs = [v for v in self.hoists if v.k is None]
        if len({v.grid.key if v.grid else 0 for v in vs}) > 1:
            self.hoists = [run.flatten(v) for v in self.hoists]
            vs = [v for v in self.hoists if v.k is None]
        grid = vs[0].grid if vs else None
        s = max((v.off for v in vs), default=0)
        n = grid.n if grid else run.chart.n
        text, space = self.built("i, j")
        for k, v in enumerate(self.hoists):
            if v.k is None:
                space[f"H{k}"] = space[f"F{k}"] = v.full.tolist()
        rows = {r: [nan] * n for r in self.rows.values()}
        space |= {f"A{r}": x for r, x in rows.items()} | {"s": s}
        exec("\n".join(text), space)
        step = space["step"]
        for i in range(min(s, n), n):
            step(i, i)
        lives = {}
        if grid:        # the larger period's bar as it stood at every bar of the chart
            names = {n_: r for n_, r in self.rows.items() if isinstance(n_, str)}
            back = "return (" + "".join(f"v{r}, " for r in names.values()) + ")"
            text = [x for x in text if not re.match(r"\s+A\d+\[i\] = ", x)] + ["    " + back]
            for k, v in enumerate(self.hoists):
                if v.k is None:
                    space[f"H{k}"] = v.live.tolist()
            exec("\n".join(text), space)
            out = [space["step"](g, j) if g >= s else (nan,) * len(names) for j, g in enumerate(grid.g.tolist())]
            lives = dict(zip(names, np.array(out, float).T))
        for n_, r in self.rows.items():
            if isinstance(n_, str) and n_ in self.names:
                run.var[n_] = V(np.array(rows[r], float), lives.get(n_), grid, s)

    def orders(self, specs):
        """with the position: the names it needs and the orders of every bar"""
        tail = []
        for k, o in enumerate(specs):
            c = self.write(o["when"])
            tail += [f"c = {c}", "if c == c and c:",
                     f"    E.order(i, S[{k}], {self.write(o['price']) if o['asks'] else None}, {self.write(o['size']) if o['size'] is not None else None})"]
        self.finish()
        run = self.run
        self.hoists = [run.flatten(v) for v in self.hoists]
        vs = [v for v in self.hoists if v.k is None]
        s, n = max((v.off for v in vs), default=0), run.chart.n
        text, space = self.built("i, j", tail)
        for k, v in enumerate(self.hoists):
            if v.k is None:
                space[f"H{k}"] = space[f"F{k}"] = v.full.tolist()
        space |= {f"A{r}": [nan] * n for r in self.rows.values()} | {"s": s, "E": self.broker, "S": specs}
        exec("\n".join(text), space)
        step, b = space["step"], self.broker
        for i in range(min(s, n), n):
            b.upto(i)
            step(i, i)


def reads(program, field="volume") -> bool:
    """does what it orders hang on this price?"""
    seen, todo = set(), [x for o in program.orders for x in (o["when"], o["size"], o["price"]) if x is not None]
    while todo:
        e = todo.pop()
        if not isinstance(e, tuple) or not e:
            continue
        if e[0] == "px" and (e[1] == field or field == "volume" and e[1] == "vwap"):
            return True
        if e[0] == "var":
            if e[1] not in seen:
                seen.add(e[1])
                todo.append(program.flat[e[1]])
        else:
            todo += [x for x in e[1:] if isinstance(x, tuple)]
    return False
