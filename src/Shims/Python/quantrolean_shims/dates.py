# MIT License
#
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
"""[AUTHOR-DATES] A script that cuts its prices to a test window (df.loc["2015-01-01":"2019-12-31"], a start and an end in
its settings, a train and a test part) names dates of its author's data. On the bars a corpus worker hands out instead
nothing or little would be left. So the dates move with the data: the script's earliest window date becomes the first
bar's day, its latest the last bar's, those between keep their place in proportion - a split at 70 % stays one, and no
part of the data gets into another. A part that is open to one side counts: with df[df.index >= SPLIT] and SPLIT the
latest date, or with an end that is now(), the window goes on to the last bar's day itself, as it does when the script
runs today; with df[df.index < SPLIT] and SPLIT the earliest date the part before it is taken as long as the rest.

Moved are full dates written as text ("2015-01-01", "20150101", with or without a time, "2015" and "2015-06" in a
slice) and as datetime(2015, 1, 1) / date(...) calls, of the years 1980-2035 (1970-01-01 is an epoch). Left alone: a
file with fewer than two different dates, one whose dates span the bars already with every split inside them, and dates
in a list, or as the keys of a dict, of more than three (holidays, meeting days, events: days of their own, not a
window)."""
from __future__ import annotations

import ast
import importlib.machinery
import re

import pandas as pd

TEXT = re.compile(r"^((?:19|20)\d\d)([-/.]?)(0?[1-9]|1[0-2])\2(0?[1-9]|[12]\d|3[01])([ T]\d\d:\d\d(?::\d\d)?)?(Z|\+00:00)?$")
YEAR = re.compile(r"^((?:19|20)\d\d)(?:-(0[1-9]|1[0-2]))?$")
CALLS = {"datetime", "date", "Timestamp"}
YEARS = range(1980, 2036)
END_NAME = re.compile(r"(?:^|_)(?:end|until|stop|to_?date)", re.I)
START_NAME = re.compile(r"(?:^|_)(?:start|begin|t0|tic)", re.I)
NOW = {"now", "today", "utcnow"}
WRAP = {"to_datetime", "Timestamp", "strptime", "fromisoformat", "datetime64", "parse", "tz_localize"}


def _day(year, month, day):
    try:
        return pd.Timestamp(int(year), int(month), int(day)) if int(year) in YEARS else None
    except ValueError:
        return None


def _text_day(value):
    m = TEXT.match(value)
    if m is None or (m.group(2) == "" and len(value.split(" ")[0].split("T")[0]) != 8):
        return None
    return _day(m.group(1), m.group(3), m.group(4))


def _call_day(node):
    f = node.func
    name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
    if name not in CALLS or len(node.args) < 3 or not all(
            isinstance(a, ast.Constant) and type(a.value) is int for a in node.args[:3]):
        return None
    y, m, d = (a.value for a in node.args[:3])
    return _day(y, m, d)


def _year_day(value, last):
    """the first or the last day of "2015" / "2015-06" as a side of a slice"""
    m = YEAR.match(value)
    if m is None or int(m.group(1)) not in YEARS:
        return None
    start = pd.Timestamp(int(m.group(1)), int(m.group(2) or 1), 1)
    return start + (pd.offsets.MonthEnd(1) if m.group(2) else pd.offsets.YearEnd(1)) if last else start


class _Dates(ast.NodeVisitor):
    """the window dates of a tree: [(node, day)]; which of them have a part open to one side"""

    def __init__(self):
        self.found = []
        self.names = {}         # name of a variable, an attribute, a parameter or a setting: its dates
        self.after, self.before = [], []    # nodes with x[node:] / x[x.index >= node], with x[:node] / x[x.index < node]
        self.ends_now = self.starts_now = False
        self._mask = 0

    def _bind(self, name, value):
        day = self._day_of(value)
        if day is not None:
            self.names.setdefault(name, set()).add(day)
        elif isinstance(value, ast.Call) and any(isinstance(x, ast.Attribute) and x.attr in NOW for x in ast.walk(value)):
            self.ends_now |= bool(END_NAME.search(name))
            self.starts_now |= bool(START_NAME.search(name))        # a stopwatch, no window

    @staticmethod
    def _name(node):
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            return node.slice.value
        return ""

    def days_of(self, node, last=False) -> set:
        while isinstance(node, ast.Call) and _call_day(node) is None and node.args and self._name(node.func) in WRAP:
            node = node.args[0]
        day = self._day_of(node)
        if day is None and isinstance(node, ast.Constant) and isinstance(node.value, str):
            day = _year_day(node.value, last)
        return {day} if day is not None else self.names.get(self._name(node), set())

    def visit_Assign(self, node):
        for x in node.targets:
            if self._name(x):
                self._bind(self._name(x), node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if node.value is not None and self._name(node.target):
            self._bind(self._name(node.target), node.value)
        self.generic_visit(node)

    def visit_keyword(self, node):
        if node.arg:
            self._bind(node.arg, node.value)
        self.generic_visit(node)

    def visit_arguments(self, node):
        args = node.posonlyargs + node.args
        for a, v in list(zip(args[len(args) - len(node.defaults):], node.defaults)) + [
                (a, v) for a, v in zip(node.kwonlyargs, node.kw_defaults) if v is not None]:
            self._bind(a.arg, v)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        self.visit(node.value)
        self._mask += 1
        self.visit(node.slice)
        self._mask -= 1

    def visit_Compare(self, node):
        if self._mask and len(node.ops) == 1:
            up = isinstance(node.ops[0], (ast.Gt, ast.GtE))
            if up or isinstance(node.ops[0], (ast.Lt, ast.LtE)):
                (self.after if up else self.before).append(node.comparators[0])
                (self.before if up else self.after).append(node.left)
        self.generic_visit(node)

    @staticmethod
    def _day_of(node):
        if isinstance(node, ast.Constant):
            return _text_day(node.value) if isinstance(node.value, str) else None
        return _call_day(node) if isinstance(node, ast.Call) else None

    def _sequence(self, node):
        if sum(self._day_of(x) is not None for x in node.elts) <= 3:
            self.generic_visit(node)

    visit_List = visit_Tuple = visit_Set = _sequence

    def visit_Dict(self, node):         # a table by day is no window, settings that name their dates are
        if sum(self._day_of(x) is not None for x in node.keys if x is not None) <= 3:
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    self._bind(k.value, v)
            self.generic_visit(node)

    def visit_Expr(self, node):
        if not isinstance(node.value, ast.Constant):      # not a docstring
            self.generic_visit(node)

    def visit_Constant(self, node):
        day = _text_day(node.value) if isinstance(node.value, str) else None
        if day is not None:
            self.found.append((node, day))

    def visit_Call(self, node):
        day = _call_day(node)
        if day is not None:
            self.found.append((node, day))
        else:
            self.generic_visit(node)

    def visit_Slice(self, node):
        if node.lower is not None and node.upper is None:
            self.after.append(node.lower)
        elif node.upper is not None and node.lower is None:
            self.before.append(node.upper)
        for x, last in ((node.lower, False), (node.upper, True)):
            day = _year_day(x.value, last) if isinstance(x, ast.Constant) and isinstance(x.value, str) else None
            if day is not None:
                self.found.append((x, day))
            elif x is not None:
                self.visit(x)


class Mover:
    """the change to one script: made with the days of the first and the last bar; `report` is None when nothing moves"""

    def __init__(self, text: str, first, last):
        self.report = None
        self.first, self.last = (pd.Timestamp(x).tz_localize(None).normalize() for x in (first, last))
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return
        seek = self._dates(tree)
        days = sorted({d for _, d in seek.found})
        if not days:
            return
        n, low, high = len(days), days[0], days[-1]
        if high < self.last and (seek.ends_now and not seek.starts_now or any(high in seek.days_of(x) for x in seek.after)):
            days.append(self.last)
        if days[-1] > low and any(low in seek.days_of(x, True) for x in seek.before):
            days.insert(0, low - (days[-1] - low))
        if len(days) < 2 or days[-1] - days[0] < pd.Timedelta(days=20) or (
                days[0] <= self.first and days[-1] >= self.last and all(self.first < d < self.last for d in days[1:-1])):
            return
        self.low, self.high = days[0], days[-1]
        self.report = {"from": [str(self.low.date()), str(self.high.date())],
                       "to": [str(self.first.date()), str(self.last.date())], "dates": n}

    @staticmethod
    def _dates(tree) -> _Dates:
        seek = _Dates()
        seek.visit(tree)
        return seek

    def day(self, day):
        share = (day - self.low) / (self.high - self.low)
        return (self.first + (self.last - self.first) * share).normalize() if day < self.high else self.last

    def change(self, tree):
        for node, old in self._dates(tree).found:
            new = self.day(old)
            if isinstance(node, ast.Call):
                for arg, value in zip(node.args, (new.year, new.month, new.day)):
                    arg.value = value
                continue
            m = TEXT.match(node.value)
            if m is None:
                node.value = str(new.date())
            else:
                sep = m.group(2)
                node.value = f"{new.year:04d}{sep}{new.month:02d}{sep}{new.day:02d}{m.group(5) or ''}{m.group(6) or ''}"
        return tree


class MovedLoader(importlib.machinery.SourceFileLoader):
    """loads a script with its window dates moved"""

    def __init__(self, name: str, path: str, mover: Mover):
        super().__init__(name, path)
        self.mover = mover

    def get_code(self, fullname):       # never from or into a bytecode cache
        return self.source_to_code(self.get_data(self.path), self.path)

    def source_to_code(self, data, path, *, _optimize=-1):
        tree = self.mover.change(ast.parse(data, filename=path))
        return compile(tree, path, "exec", dont_inherit=True, optimize=_optimize)
