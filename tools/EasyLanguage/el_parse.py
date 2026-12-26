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
"""EasyLanguage front end: lexer, parser and unit splitter.

A corpus file (.els as plain text) holds one or more studies - functions, indicators, strategies - one after the other;
each starts with its declarations (inputs, variables, arrays, constants) and is usually preceded by a comment that names
it. `parse_file(text)` returns the units with their declarations and statements as small tuples:

  expressions   ("num", value) ("str", text) ("bool", value) ("name", lname, original) ("index", expr, [index exprs])
                ("call", lname, original, [args]) ("un", op, expr) ("bin", op, left, right)
                ("ofdata", expr, number expr)      an expression of another data series of the chart
                ("cross", "over"|"under", left, right)
  statements    ("assign", target, expr) ("if", cond, then_stmt, else_stmt|None) ("block", [stmts])
                ("for", var, start, end, step(+1|-1), stmt) ("while", cond, stmt) ("repeat", [stmts], cond)
                ("once", cond|None, stmt) ("switch", expr, [(labels, stmt)], else_stmt|None)
                ("order", verb, name|None, from_entry|None, qty|None, qty_total, timing, kind, price|None)
                ("callstmt", lname, original, [args]) ("plot", ...) ("empty",)

Names are compared in lower case (EasyLanguage is not case sensitive); the original spelling travels with them."""
from __future__ import annotations

import re

KEYWORDS = {"if", "then", "else", "begin", "end", "for", "to", "downto", "while", "repeat", "until", "and", "or", "not",
            "once", "switch", "case", "default", "crosses", "cross", "over", "under", "above", "below"}
DECL = {"input", "inputs", "var", "vars", "variable", "variables", "array", "arrays", "const", "consts", "constant",
        "constants"}
TYPE_WORDS = {"numeric", "numericsimple", "numericseries", "numericref", "numericarray", "numericarrayref",
              "truefalse", "truefalsesimple", "truefalseseries", "truefalseref", "truefalsearray", "string",
              "stringsimple", "stringseries", "stringref", "stringarray", "double", "float", "int", "integer", "long",
              "bool", "boolean", "intrabarpersist", "barspersist"}
ORDER_VERBS = {"buy", "sell", "sellshort", "buytocover", "exitlong", "exitshort"}
LOTS = ("shares", "share", "contracts", "contract", "lots", "lot", "units", "unit")


class ElError(Exception):
    """a construct the translator does not handle; the message names it and its line"""


_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<lcomment>//[^\n]*)
  | (?P<bcomment>\{.*?\})
  | (?P<num>\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)
  | (?P<str>"[^"\n]*")
  | (?P<id>[A-Za-z_#$][A-Za-z0-9_.$#]*)
  | (?P<op><>|<=|>=|\+=|-=|[-+*/=<>()\[\],;:])
  | (?P<bad>.)
""", re.S | re.X)


class Tok:
    __slots__ = ("kind", "text", "line", "low")

    def __init__(self, kind, text, line):
        self.kind, self.text, self.line, self.low = kind, text, line, text.lower()

    def __repr__(self):
        return f"{self.kind}:{self.text}@{self.line}"


# [UNIT-HEADER] published listings separate their studies with a line "Indicator: <name>", "Strategy: <name>",
# "Function: <name>" (no EasyLanguage statement starts with such a word and a colon): it becomes a unit marker
_HEADER = re.compile(r"(?mi)^[ \t]*(indicator|strategy|function|signal|showme|paintbar)[ \t]*:[ \t]*([^\r\n]*)$")


def _mark_headers(text: str) -> str:
    def mark(m):
        name = re.sub(r"[{}]", "", m.group(2)).strip()
        return "{#UNIT " + m.group(1).lower() + " " + name + "}"
    return _HEADER.sub(mark, text)


def lex(text: str) -> list[Tok]:
    out, line = [], 1
    for m in _TOKEN.finditer(_mark_headers(text)):
        kind, s = m.lastgroup, m.group()
        if kind == "bad":
            raise ElError(f"line {line}: character {s!r}")
        if kind == "bcomment" and s.startswith("{#UNIT "):
            out.append(Tok("unit", s[7:-1], line))
        elif kind in ("lcomment", "bcomment"):
            out.append(Tok("comment", s, line))
        elif kind != "ws":
            if kind == "id" and s.endswith("."):
                raise ElError(f"line {line}: name {s!r}")
            out.append(Tok(kind, s, line))
        line += s.count("\n")
    out.append(Tok("eof", "", line))
    return out


class Parser:
    def __init__(self, toks: list[Tok]):
        self.all = toks
        self.toks = [t for t in toks if t.kind != "comment"]
        self.i = 0
        self.inner: list[dict] = []        # [INNER-DECLARATION] declarations found between a block's statements

    # -------------------------------------------------------------------------------------------- token helpers
    @property
    def t(self) -> Tok:
        return self.toks[self.i]

    def peek(self, k=1) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def at(self, *lows) -> bool:
        return self.t.low in lows and self.t.kind in ("id", "op")

    def take(self) -> Tok:
        t = self.t
        self.i += 1
        return t

    def expect(self, low: str) -> Tok:
        if self.t.low != low:
            raise ElError(f"line {self.t.line}: expected {low!r}, found {self.t.text!r}")
        return self.take()

    def accept(self, *lows) -> bool:
        if self.at(*lows):
            self.i += 1
            return True
        return False

    # -------------------------------------------------------------------------------------------- declarations
    def decl_block(self) -> tuple[str, list]:
        kw = self.take().low
        kind = {"input": "input", "inputs": "input", "var": "var", "vars": "var", "variable": "var",
                "variables": "var", "array": "array", "arrays": "array"}.get(kw, "const")
        self.expect(":")
        items = []
        while True:
            mods = []
            while self.t.kind == "id" and self.t.low in TYPE_WORDS and self.peek().kind == "id":
                mods.append(self.take().low)
            if self.t.kind != "id":
                raise ElError(f"line {self.t.line}: declaration name expected, found {self.t.text!r}")
            name = self.take()
            dims = []
            if self.at("["):
                self.take()
                dims.append(self.expr())
                while self.accept(","):
                    dims.append(self.expr())
                self.expect("]")
                if kind == "var":
                    kind_item = "array"
                else:
                    kind_item = kind
            else:
                kind_item = kind
            init = data = None
            if self.accept("("):
                if self.t.kind == "id" and self.t.low in TYPE_WORDS and self.peek().low in (")", ","):
                    mods.append(self.take().low)      # a function input: Price(numericseries)
                else:
                    init = self.expr()
                while self.accept(","):                # x(0, data2): a variable of the second series
                    m = re.fullmatch(r"data(\d+)", self.t.low)
                    if m:
                        self.take()
                        data = int(m.group(1))
                    else:
                        self.expr()
                self.expect(")")
            elif self.accept("="):
                init = self.expr()
            items.append({"kind": kind_item, "name": name.low, "orig": name.text, "mods": mods, "dims": dims,
                          "init": init, "line": name.line, "data": data})
            if self.accept(","):
                continue
            self.expect(";")
            return kind, items

    # -------------------------------------------------------------------------------------------- statements
    def statements_until(self, stops) -> list:
        out = []
        while not (self.t.kind == "eof" or self.at(*stops)):
            out.append(self.statement())
        return out

    def block_or_stmt(self):
        if self.at("begin"):
            self.take()
            body = self.statements_until(("end",))
            self.expect("end")
            self.accept(";")
            return ("block", body)
        return self.statement()

    def statement(self):
        t = self.t
        if t.kind == "op" and t.text == ";":
            self.take()
            return ("empty",)
        if t.kind == "id" and t.low in DECL and self.peek().text == ":":
            self.inner.extend(self.decl_block()[1])
            return ("empty",)
        if self.at("begin"):
            return self.block_or_stmt()
        if self.at("if"):
            self.take()
            cond = self.expr()
            self.expect("then")
            then = self.block_or_stmt() if not self.at("else") else ("empty",)
            if self.at("else"):
                self.take()
                other = self.block_or_stmt()
                return ("if", cond, then, other)
            return ("if", cond, then, None)
        if self.at("for"):
            self.take()
            var = self.take()
            self.expect("=")
            start = self.expr()
            step = 1
            if self.accept("downto"):
                step = -1
            else:
                self.expect("to")
            end = self.expr()
            return ("for", var.low, start, end, step, self.block_or_stmt())
        if self.at("while"):
            self.take()
            cond = self.expr()
            return ("while", cond, self.block_or_stmt())
        if self.at("repeat"):
            self.take()
            body = self.statements_until(("until",))
            self.expect("until")
            cond = self.expr()
            self.accept(";")
            return ("repeat", body, cond)
        if self.at("once"):
            self.take()
            cond = None
            if self.at("("):
                self.take()
                cond = self.expr()
                self.expect(")")
            return ("once", cond, self.block_or_stmt())
        if self.at("switch"):
            return self.switch()
        if self.at("throw"):
            # [THROW] `throw Exception.Create("message")`: the study stops with the message
            self.take()
            value = self.expr()
            self.accept(";")
            return ("throw", value)
        if t.kind == "id" and self.is_order_start():
            return self.order()
        if t.kind == "id":
            target = self.postfix(self.primary_name())
            if self.at("=", "+=", "-="):
                op = self.take().text
                value = self.expr()
                if op != "=":
                    value = ("bin", op[0], target, value)
                self.accept(";")
                return ("assign", target, value)
            self.accept(";")
            if target[0] == "call":
                return ("callstmt", target[1], target[2], target[3])
            if target[0] == "name":
                return ("callstmt", target[1], target[2], [])
            raise ElError(f"line {t.line}: statement {t.text!r}")
        raise ElError(f"line {t.line}: statement starting with {t.text!r}")

    def switch(self):
        self.take()
        self.expect("(")
        value = self.expr()
        self.expect(")")
        self.expect("begin")
        cases, default = [], None
        while not self.at("end"):
            if self.accept("default"):
                self.expect(":")
                default = ("block", self.statements_until(("case", "default", "end")))
                continue
            self.expect("case")
            labels = [self.case_label()]
            while self.accept(","):
                labels.append(self.case_label())
            self.expect(":")
            cases.append((labels, ("block", self.statements_until(("case", "default", "end")))))
        self.expect("end")
        self.accept(";")
        return ("switch", value, cases, default)

    def case_label(self):
        lo = self.expr()
        if self.accept("to"):
            return ("range", lo, self.expr())
        return ("value", lo)

    # -------------------------------------------------------------------------------------------- orders
    def is_order_start(self) -> bool:
        low = self.t.low
        nxt = self.peek().low
        if low in ("buy", "sell") and nxt in ("short", "to"):
            return True
        if low not in ORDER_VERBS:
            return False
        # an order verb used as a variable would be followed by '=' or '['
        return nxt not in ("=", "[", "+=", "-=")

    def order(self):
        line = self.t.line
        verb = self.take().low
        if verb == "sell" and self.accept("short"):
            verb = "sellshort"
        elif verb == "buy" and self.at("to") and self.peek().low == "cover":
            self.take()
            self.take()
            verb = "buytocover"
        verb = {"exitlong": "sell", "exitshort": "buytocover"}.get(verb, verb)
        name = from_entry = qty = None
        total = False
        if self.at("("):
            self.take()
            name = self.expr()
            self.expect(")")
        if self.at("from"):
            self.take()
            self.expect("entry")
            self.expect("(")
            from_entry = self.expr()
            self.expect(")")
        def quantity():
            """[ALL-CONTRACTS] `all` or no number is the size of the position (an entry: of the settings)"""
            n = None
            if not self.accept("all") and (not self.at(*LOTS) or self.peek().low in LOTS):
                n = self.expr()       # `unit shares`: a variable of that name
            self.accept(*LOTS)
            return n, self.accept("total")
        if not self.at("next", "this") and not (self.at("at", "on") and self.peek().low in ("next", "this")):
            qty, total = quantity()
        self.accept("at", "on") if self.peek().low in ("next", "this") and self.peek(2).low == "bar" else None
        timing = None
        if self.accept("next"):
            self.expect("bar")
            timing = "next"
        elif self.accept("this"):
            self.expect("bar")
            timing = "this"
        else:
            raise ElError(f"line {line}: order without 'next bar' / 'this bar'")
        if qty is None and (self.at("all", *LOTS) or self.t.kind == "num" and self.peek().low in LOTS or
                            self.t.kind == "id" and (self.peek().low in LOTS or self.peek().text == "(") and self.lots_follow()):
            qty, total = quantity()   # [QUANTITY-LAST] Buy this bar n contracts at close
        self.accept("on", "at")
        if self.at("a") and self.peek().kind in ("id", "num"):
            self.take()               # a word the language skips
        kind, price = None, None
        if self.at("market"):
            self.take()
            kind = "market"
        elif self.at("open") and timing == "next":
            self.take()
            kind = "market"
        elif self.at("close") and timing == "this" and self.peek().low in (";", "else", "end"):
            self.take()
            kind = "close"
        else:
            price = self.expr()
            if self.at("stop"):
                self.take()
                kind = "stop"
            elif self.at("limit"):
                self.take()
                kind = "limit"
            else:
                raise ElError(f"line {line}: order price without stop / limit")
            if self.at("limit") and kind == "stop":
                raise ElError(f"line {line}: stop limit order")
        if kind in ("stop", "limit") and timing == "this":
            raise ElError(f"line {line}: 'this bar' stop / limit order")
        if timing == "this" and kind == "market":
            kind = "close"
        self.accept(";")
        return ("order", verb, name, from_entry, qty, total, timing, kind, price, line)

    def lots_follow(self) -> bool:
        """an expression followed by the word contracts or shares starts here"""
        i = self.i
        try:
            self.expr()
            return self.at(*LOTS)
        except ElError:
            return False
        finally:
            self.i = i

    # -------------------------------------------------------------------------------------------- expressions
    def expr(self):
        return self.or_expr()

    def or_expr(self):
        left = self.and_expr()
        while self.at("or"):
            self.take()
            left = ("bin", "or", left, self.and_expr())
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.at("and"):
            self.take()
            left = ("bin", "and", left, self.not_expr())
        return left

    def not_expr(self):
        if self.at("not"):
            self.take()
            return ("un", "not", self.not_expr())
        return self.cmp_expr()

    def cmp_expr(self):
        left = self.add_expr()
        while True:
            if self.at("=", "<>", "<", ">", "<=", ">="):
                op = self.take().text
                left = ("bin", op, left, self.add_expr())
            elif self.at("crosses", "cross"):
                self.take()
                d = self.take().low
                if d in ("over", "above"):
                    direction = "over"
                elif d in ("under", "below"):
                    direction = "under"
                else:
                    raise ElError(f"line {self.t.line}: crosses {d!r}")
                left = ("cross", direction, left, self.add_expr())
            else:
                return left

    def add_expr(self):
        left = self.mul_expr()
        while self.at("+", "-"):
            op = self.take().text
            left = ("bin", op, left, self.mul_expr())
        return left

    def mul_expr(self):
        left = self.unary()
        if self.at("point", "points") and left[0] == "num" and self.peek().text not in ("(", "[", "="):
            self.take()               # [POINTS] 20 points: twenty steps of the price scale
            left = ("bin", "/", left, ("name", "pricescale", "PriceScale"))
        while self.at("*", "/"):
            op = self.take().text
            left = ("bin", op, left, self.unary())
        return left

    def unary(self):
        if self.at("-"):
            self.take()
            return ("un", "-", self.unary())
        if self.at("+"):
            self.take()
            return self.unary()
        return self.postfix(self.primary())

    def primary(self):
        t = self.t
        if t.kind == "num":
            self.take()
            return ("num", float(t.text))
        if t.kind == "str":
            self.take()
            return ("str", t.text[1:-1])
        if t.kind == "op" and t.text == "(":
            self.take()
            e = self.expr()
            self.expect(")")
            return e
        if t.kind == "id":
            if t.low in ("true", "false"):
                self.take()
                return ("bool", t.low == "true")
            return self.primary_name()
        raise ElError(f"line {t.line}: expression starting with {t.text!r}")

    def primary_name(self):
        t = self.take()
        if t.kind != "id":
            raise ElError(f"line {t.line}: name expected, found {t.text!r}")
        if self.at("("):
            self.take()
            args = []
            if not self.at(")"):
                args.append(self.argument())
                while self.accept(","):
                    args.append(self.argument())
            self.expect(")")
            return ("call", t.low, t.text, args)
        return ("name", t.low, t.text)

    def argument(self):
        e = self.expr()
        while self.accept(":"):       # [PRINT-FORMAT] Print(Close:6:2): the width and the decimals of the text
            self.add_expr()
        return e

    def data_number(self):
        """[DATA-SERIES] the number after `of`: data2, data(2), data(an input)"""
        self.expect("of")
        t = self.take()
        m = re.fullmatch(r"data(\d+)", t.low)
        if m:
            return ("num", float(m.group(1)))
        if t.low == "data" and self.at("("):
            self.take()
            n = self.expr()
            self.expect(")")
            return n
        raise ElError(f"line {t.line}: 'of {t.text}'")

    def postfix(self, e):
        while self.at("[") or (self.at("of") and self.peek().low.startswith("data")):
            if self.at("of"):
                e = ("ofdata", e, self.data_number())
                continue
            self.take()
            idx = [self.expr()]
            while self.accept(","):
                idx.append(self.expr())
            self.expect("]")
            e = ("index", e, idx)
        if self.at("next") and self.peek().low == "bar" and e[0] == "name":
            # [NEXT-BAR] the open, date and time of the next bar are known when a strategy calculates at its open
            which = {"open": "open", "o": "open", "date": "date", "d": "date", "time": "time", "t": "time"}.get(e[1])
            if which is None:
                raise ElError(f"line {self.t.line}: '{e[2]} next bar'")
            self.take()
            self.take()
            return ("nextbar", which)
        return e


def split_units(text: str) -> list[dict]:
    """the studies of a file: a new one starts at a header or, without headers, where after statements inputs are declared or a
    name of the study is declared again ([LATE-DECLARATIONS] other declarations between statements belong to the study)"""
    toks = lex(text)
    p = Parser(toks)
    units, cur = [], None
    header = None
    while p.t.kind != "eof":
        start_tok = p.t
        if p.t.kind == "unit":
            kind, _, name = p.take().text.partition(" ")
            header = (kind, name.strip())
            cur = None
            continue
        if header is not None and cur is None:
            cur = {"decls": [], "stmts": [], "line": start_tok.line, "comment": _comment_before(toks, start_tok),
                   "header": header}
            units.append(cur)
            header = None
        if p.t.low == "using" and p.t.kind == "id" and p.peek().kind == "id" and p.peek(2).text == ";":
            # [USING] `using elsystem;`: a namespace directive of object-oriented EasyLanguage; the objects themselves
            # are reported where the code uses them
            if cur is None:
                cur = {"decls": [], "stmts": [], "line": start_tok.line,
                       "comment": _comment_before(toks, start_tok)}
                units.append(cur)
            cur.setdefault("using", []).append(p.peek().low)
            p.take()
            p.take()
            p.take()
            continue
        if p.t.text == "[" and p.peek().kind == "id" and p.peek(2).text == "=":
            # [ATTRIBUTE] [IntrabarOrderGeneration = false], [LegacyColorValue = true] ...: before a study's
            # declarations; after statements it starts the next study
            if cur is None or cur["stmts"]:
                cur = {"decls": [], "stmts": [], "line": start_tok.line,
                       "comment": _comment_before(toks, start_tok)}
                units.append(cur)
            p.take()
            name = p.take().low
            p.take()
            value = p.take().low
            p.expect("]")
            p.accept(";")
            cur.setdefault("attrs", {})[name] = value
            continue
        if p.t.kind == "id" and p.t.low in DECL and p.peek().text == ":":
            if cur is None:
                cur = {"decls": [], "stmts": [], "line": start_tok.line, "comment": _comment_before(toks, start_tok)}
                units.append(cur)
            try:
                kind, items = p.decl_block()
            except ElError as e:
                _resync(p, cur, e)
                continue
            if cur["stmts"] and not cur.get("header") and (kind == "input" or {d["name"] for d in items} & {d["name"] for d in cur["decls"]}):
                cur = {"decls": [], "stmts": [], "line": start_tok.line, "comment": _comment_before(toks, start_tok)}
                units.append(cur)
            cur["decls"].extend(items)
            continue
        if cur is None:
            cur = {"decls": [], "stmts": [], "line": start_tok.line, "comment": _comment_before(toks, start_tok)}
            units.append(cur)
        try:
            cur["stmts"].append(p.statement())
        except ElError as e:
            _resync(p, cur, e)
        cur["decls"].extend(p.inner)
        p.inner.clear()
    return units


def one_study(units: list[dict]) -> list[dict]:
    """[LATE-DECLARATIONS] the parts of a file without headers as one study: its author declares between the statements"""
    if len(units) < 2 or any(u.get("header") for u in units):
        return units
    u = {"decls": [d for x in units for d in x["decls"]], "stmts": [s for x in units for s in x["stmts"]],
         "line": units[0]["line"], "comment": units[0]["comment"], "attrs": {}}
    for x in units:
        u["attrs"].update(x.get("attrs") or {})
    return [u]


def _resync(p: Parser, cur: dict, e: ElError) -> None:
    """[UNIT-RESYNC] in a listing whose studies carry headers ("Indicator: <name>" ...), a study that does not parse
    keeps its error and parsing goes on at the next header, so the file's other studies stay; without a header after
    it the error stops the file"""
    if not cur.get("header") or not any(t.kind == "unit" for t in p.toks[p.i:]):
        raise e
    cur["error"] = str(e)
    while p.t.kind not in ("unit", "eof"):
        p.take()


def _comment_before(toks: list[Tok], tok: Tok) -> str:
    i = toks.index(tok)
    parts = []
    while i > 0 and toks[i - 1].kind == "comment":
        i -= 1
        parts.insert(0, toks[i].text)
    return "\n".join(parts)
