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
"""ntsl.py: strategies written in NTSL, the language of Nelogica's Profit (Brazil), as Python that runs bar by bar.

    units(text) -> [Unit]      the scripts of a file (published files hold several, with prose between them)
    Unit.source                the Python of its code area: flow(i), run once at the close of bar i
    ntsl_market.py             bars, clock and orders; ntsl_studies.py the language's indicators

How the language is read (after the maker's public manual):
- Pascal with English or Portuguese words (`se ... entao ... senao`, `inicio ... fim`), names in any case, accents ignored.
- [SERIES] A variable the script reads with brackets (x[1]) is a series: it starts every bar at zero and keeps its past. Any other variable
  keeps its value from bar to bar; an integer drops the decimals of what it is given. A variable handed to a function that asks for a
  series (Media(9, x)) has its past kept too.
- [STUDIES] An indicator of prices alone is calculated once for all bars; one of a variable of the script is carried along bar by bar.
  |n| picks its line, [n] looks n bars back.
- [RUN-AGAIN] After an entry the code runs once more on the bar that sent the order, and what it says about leaving is good for the rest
  of the bar the entry was filled in.
A script that asks for something no price bar holds (the order book, the aggressor's side, another asset) is refused with the name."""
from __future__ import annotations

import re
import unicodedata


class NtslError(Exception):
    """a construct the translator does not handle; the message names it and its line"""


WORDS = {"inicio": "begin", "fim": "end", "se": "if", "entao": "then", "senao": "else", "e": "and", "ou": "or", "nao": "not", "para": "for", "ate": "to",
         "faca": "do", "enquanto": "while", "repita": "repeat", "entrada": "input", "parametro": "input", "parametros": "input", "variavel": "var",
         "variaveis": "var", "constante": "const", "funcao": "function", "procedimento": "procedure", "verdadeiro": "true", "falso": "false",
         "inputs": "input", "vars": "var", "consts": "const", "xor": "xor", "decrescente": "downto"}
NAMES = {"fechamento": "close", "fech": "close", "abertura": "open", "maxima": "high", "minima": "low", "quantidade": "quantity", "data": "date", "hora": "time",
         "maximo": "high", "minimo": "low", "vol": "volume"}
KEYWORDS = {"begin", "end", "if", "then", "else", "and", "or", "not", "for", "to", "downto", "do", "while", "repeat", "until", "input", "var", "const",
            "function", "procedure", "true", "false", "div", "mod", "xor", "of", "array", "initialization", "case", "break", "continue", "exit"}
TYPES = {"float": "float", "real": "float", "integer": "int", "inteiro": "int", "boolean": "bool", "logico": "bool", "booleano": "bool", "booleana": "bool", "cadeia": "str", "texto": "str", "string": "str", "serie": "series", "series": "series", "double": "float",
         "int": "int", "bool": "bool"}
SERIES = {"open": "O", "high": "H", "low": "L", "close": "C", "volume": "V", "quantity": "Q"}
VIRTUAL = {"range": "(H[{j}] - L[{j}])", "medianprice": "((H[{j}] + L[{j}]) / 2)", "typicalprice": "((H[{j}] + L[{j}] + C[{j}]) / 3)", "myprice": "((H[{j}] + L[{j}] + C[{j}]) / 3)",
           "avgprice": "((O[{j}] + H[{j}] + L[{j}] + C[{j}]) / 4)", "weightedclose": "((H[{j}] + L[{j}] + 2 * C[{j}]) / 4)"}
CLOCK = {"time": "TIME", "date": "DATE", "currenttime": "ENDS", "currentdate": "DATE", "lastcalctime": "ENDS", "lastcalcdate": "DATE", "timeexchange": "TIME", "currentassetdate": "DATE",
         "today": "DATE", "currentbar": "BAR", "barcount": "BAR"}
# the state of the position; [n] of these reads what it was at the close n bars back
STATE = {"buyposition": "max(M.pos, 0)", "sellposition": "max(-M.pos, 0)", "position": "M.pos", "positionqty": "M.pos", "buypositionqty": "max(M.pos, 0)", "sellpositionqty": "max(-M.pos, 0)",
         "hasposition": "(M.pos != 0)", "isbought": "(M.pos > 0)", "issold": "(M.pos < 0)", "buyprice": "(M.price if M.pos > 0 else 0.0)", "sellprice": "(M.price if M.pos < 0 else 0.0)",
         "price": "(M.price if M.pos else 0.0)"}
CALLS = {"openresult": "M.open_result()", "haspendingorders": "bool(M.new)", "numberofpendingorders": "len(M.new)", "cancelpendingorders": "M.cancel()", "closeposition": "M.close_position()",
         "reverseposition": "M.reverse()", "minpriceincrement": "M.tick", "minorderincrement": "1", "minorderqty": "1", "lote": "1", "lastbaronchart": "(i == LAST)", "maxbarsback": "i", "maxbarsforward": "0",
         "barduration": "M.minutes", "bardurationf": "M.minutes", "bartype": "0", "graphicinterval": "M.minutes", "graphicoffset": "0", "contadordecandle": "COUNT[i]", "random": "0", "getasset": "''", "isbmf": "True"}
RESULT = {"dailyresult": ("M.daily_result({0})", "True"), "lasttraderesult": ("M.last_result()", None), "automationresult": ("M.total_result({0})", "True"), "avgtraderesult": ("M.mean_result()", None),
          "avgtraderesultdaily": ("M.mean_result()", None)}
SIDES = {"buyatmarket": ("buy", 0), "buylimit": ("buy", 1), "buystop": ("buy", 2), "sellshortatmarket": ("short", 0), "sellshortlimit": ("short", 1), "sellshortstop": ("short", 2),
         "buytocoveratmarket": ("cover", 0), "buytocoverlimit": ("cover", 1), "buytocoverstop": ("cover", 2), "selltocoveratmarket": ("sell", 0), "selltocoverlimit": ("sell", 1),
         "selltocoverstop": ("sell", 2), "selltocover": ("sell", 0), "buytocover": ("cover", 0), "sellatmarket": ("sell", 0)}
SHOWS = {"plot", "plotn", "paintbar", "paintvar", "plottext", "horizontalline", "horizontallinecustom", "verticalline", "verticallinecustom", "setplotcolor", "setplotwidth", "setplotstyle", "setplottype", "noplot",
         "alert", "consolelog", "linesegment", "plotcandle", "xray", "select", "setplotname", "plotline", "showmessage", "setfontsize"}
MATH = {"c_doji": "int(abs(O[i] - C[i]) <= (H[i] - L[i]) * ({0}) / 100)", "abs": "abs({0})", "sqrt": "root({0})", "square": "({0}) ** 2", "power": "power({0}, {1})", "powerf": "power({0}, {1})", "exp": "math.exp({0})", "expvalue": "math.exp({0})", "log": "logarithm({0})",
        "logn": "logarithm({0})", "sin": "math.sin({0})", "cos": "math.cos({0})", "sine": "math.sin(math.radians({0}))", "cosine": "math.cos(math.radians({0}))", "tangent": "math.tan(math.radians({0}))",
        "arctangent": "math.degrees(math.atan({0}))", "floor": "math.floor({0})", "ceiling": "math.ceil({0})", "round": "half({0})", "intportion": "int({0})", "fracportion": "math.fmod({0}, 1.0)", "trunc": "int({0})", "int": "int({0})",
        "max": "max({0}, {1})", "min": "min({0}, {1})", "mod": "rest({0}, {1})", "neg": "-abs({0})", "pos": "abs({0})", "sign": "sign({0})", "comparefloat": "sign(round(({0}) - ({1}), int({2})))", "floattostring": "str({0})",
        "booltostring": "str({0})", "substring": "str({0})[int({1}):int({1}) + int({2})]", "timetominutes": "to_minutes({0})", "minutestotime": "from_minutes({0})", "calctime": "from_minutes(to_minutes({0}) + ({1}))",
        "dayofweek": "weekday({0})", "dayofmonth": "int({0}) % 100", "month": "int({0}) // 100 % 100", "year": "1900 + int({0}) // 10000", "calcdate": "add_days({0}, {1})", "eldate": "el_date({0}, {1}, {2})", "rgb": "0",
        "monday": "1", "tuesday": "2", "wednesday": "3", "thursday": "4", "friday": "5", "saturday": "6", "sunday": "0", "inttostr": "str({0})", "strtoint": "int({0})", "inttofloat": "float({0})"}
OPTIONAL = {"comparefloat": ["2"], "round": ["0"]}
DAYS = {"closed": "C", "opend": "O", "highd": "H", "lowd": "L", "volumed": "V", "closew": "C", "openw": "O", "highw": "H", "loww": "L", "closem": "C", "openm": "O", "highm": "H", "lowm": "L"}
# functions of a series and a number: where the series and the number stand
OF_SERIES = {"media": (1, 0), "mediaexp": (1, 0), "waverage": (0, 1), "xaverage": (0, 1), "highest": (0, 1), "lowest": (0, 1), "highestbar": (0, 1), "lowestbar": (0, 1), "summation": (0, 1), "stddevs": (0, 1),
             "triaverage": (0, 1), "midpoint": (0, 1), "rateofchange": (0, 1), "percentchange": (0, 1), "harmonicmean": (0, 1), "wellessum": (0, 1), "ulcerindex": (0, 1), "cum": (0, None)}
CARRIED = {"media", "mediaexp", "waverage", "xaverage", "highest", "lowest", "highestbar", "lowestbar", "summation", "stddevs"}
CONSTANTS = {"kaarithmetic": "0", "kaexponential": "1", "kawelles": "2", "kaweighted": "3", "kaadx": "4", "tvclose": "0", "tvopen": "1", "tvmax": "2", "tvmin": "3", "math_pi": "math.pi", "math_euler": "math.e", "math_e": "math.e",
             "math_sqrt2": "math.sqrt(2)", "oscompra": "1", "osbuy": "1", "osvenda": "2", "ossell": "2", "otmarket": "0", "otlimit": "1", "otstoplimit": "2", "otstop": "2"}
NO_DATA = re.compile(r"agres|aggress|agent|bidprice|askprice|bidsize|asksize|bookspread|offercount|totalbuyqtd|totalsellqtd|openinterest|impliedvol|ptax|volumeatprice|trades$|timeagr|nelogica|euroinvest|spread$|^(delta|gamma|vega|theta|rho|strike)$")

TOKEN = re.compile(r"(?P<ws>\s+)|(?P<com>//[^\n]*|\{[^}]*\}|\(\*.*?\*\))|(?P<num>\d+\.\d+|\.\d+|\d+(?!\.\d))|(?P<str>\"[^\"\n]*\"|'[^'\n]*')|(?P<id>[A-Za-z_][A-Za-z0-9_]*)"
                   r"|(?P<op>:=|<>|<=|>=|\.\.|[-+*/=<>()\[\],;:|.])|(?P<bad>.)", re.S)


def plain(text: str) -> str:
    """the text without accents and typographic quotes"""
    text = text.replace(chr(0x201C), '"').replace(chr(0x201D), '"').replace(chr(0x2018), "'").replace(chr(0x2019), "'").replace(chr(0xA0), " ").replace(chr(0xFEFF), "")
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


class Tok:
    __slots__ = ("kind", "text", "low", "line")

    def __init__(self, kind, text, line):
        self.kind, self.text, self.line = kind, text, line
        low = text.lower()
        self.low = WORDS.get(low, low) if kind == "id" else text

    def __repr__(self):
        return f"{self.text}@{self.line}"


def lex(text: str) -> list:
    out, line = [], 1
    for m in TOKEN.finditer(plain(text)):
        kind, s = m.lastgroup, m.group()
        if kind not in ("ws", "com"):
            out.append(Tok(kind, s, line))
        line += s.count("\n")
    out += [Tok("eof", "", line)] * 3
    return out


class Unit:
    """one script: its declarations and the statements of its code area"""

    def __init__(self, line):
        self.line, self.inputs, self.consts, self.vars, self.arrays, self.functions, self.given = line, {}, {}, {}, {}, {}, {}
        self.body, self.first, self.orders, self.error, self.source, self.alias, self.title = [], [], 0, None, "", {}, ""


class Parser:
    def __init__(self, toks):
        self.toks, self.p, self.unit, self.inside = toks, 0, None, False

    @property
    def t(self):
        return self.toks[self.p]

    def ahead(self, k=1):
        return self.toks[min(self.p + k, len(self.toks) - 1)]

    def at(self, *lows):
        return self.t.low in lows and self.t.kind != "str"

    def take(self):
        t = self.t
        self.p += 1
        return t

    def accept(self, *lows):
        if self.at(*lows):
            self.p += 1
            return True
        return False

    def expect(self, low):
        if not self.at(low):
            raise NtslError(f"line {self.t.line}: {low!r} expected, {self.t.text[:30]!r} found")
        return self.take()

    def name(self):
        if self.t.kind != "id" or self.t.low in KEYWORDS and self.t.text.lower() not in WORDS:
            raise NtslError(f"line {self.t.line}: a name expected, {self.t.text[:30]!r} found")
        return self.take().text.lower()

    # -- a script ----------------------------------------------------------------------------------------------------------------
    def script(self) -> Unit:
        u = self.unit = Unit(self.t.line)
        self.inside = False
        while True:
            if self.accept("input"):
                self.section(self.one_input)
            elif self.accept("const"):
                self.section(self.one_const)
            elif self.accept("var"):
                self.section(self.one_var)
            elif self.at("function", "procedure"):
                self.function()
            elif self.at("initialization"):
                self.take()
                u.first = [self.block()]
                self.accept(";")
            elif self.at("begin"):
                break
            elif self.declares():
                self.section(self.one_var)
            else:
                raise NtslError(f"line {self.t.line}: a script does not start with {self.t.text[:30]!r}")
        self.inside = True
        u.body = [self.block()]
        self.accept(";")
        self.accept(".")
        if self.at("initialization"):
            self.take()
            u.first = [self.block()]
            self.accept(";")
        return u

    def declares(self) -> bool:
        """a declaration follows without the word var before it: a, b : Float"""
        p = self.p
        while self.toks[p].kind == "id" and self.toks[p + 1].text == ",":
            p += 2
        return self.toks[p].kind == "id" and self.toks[p + 1].text == ":" and self.toks[p + 2].text.lower() in (*TYPES, "array")

    def section(self, one):
        while self.t.kind == "id" and (self.t.low not in KEYWORDS or self.t.low in ("and",) and self.ahead().text in (":", ",", "(")):
            one()
            while self.accept(";", ","):
                pass

    def one_input(self):
        n = self.name()
        if self.accept("="):
            self.unit.inputs[n] = self.expr()
            return
        self.expect("(")
        self.unit.inputs[n] = self.expr()
        if self.at(","):
            raise NtslError(f"line {self.t.line}: input {n} names another asset")
        self.expect(")")

    def one_const(self):
        n = self.name()
        if self.accept(":"):
            self.take()
        if not self.accept("="):
            self.expect(":=")
        self.unit.consts[n] = self.expr()

    def var_names(self) -> tuple:
        names = [self.name()]
        while self.accept(","):
            if self.t.kind != "id":
                break
            names.append(self.name())
        self.expect(":")
        size = None
        if self.accept("array"):
            self.expect("[")
            a = self.expr()
            b = self.expr() if self.accept("..") else None
            self.expect("]")
            self.expect("of")
            size = (("num", "0"), a) if b is None else (a, b)
        kind = self.take().text.lower()
        if kind not in TYPES:
            raise NtslError(f"line {self.t.line}: type {kind[:30]!r}")
        return names, TYPES[kind], size

    def one_var(self):
        names, kind, size = self.var_names()
        start = self.expr() if self.accept("=") or self.accept(":=") else None
        for n in names:
            if size:
                self.unit.arrays[n] = (kind, size)
            else:
                self.unit.vars[n] = (kind, start)

    def function(self):
        proc = self.take().low == "procedure"
        n, params, local, given = self.name(), [], {}, set()
        if self.accept("("):
            while not self.at(")"):
                back = self.accept("var") or self.t.low == "out" and self.ahead().kind == "id" and bool(self.take())
                names, kind, size = self.var_names()
                given |= set(names) if back else set()
                if size:
                    raise NtslError(f"line {self.t.line}: an array handed to {n}")
                params += [(x, kind) for x in names]
                self.accept(";")
            self.expect(")")
        if self.accept(":"):
            self.take()
        if not self.at("begin", "var"):
            self.expect(";")
        while self.accept("var"):
            keep, self.unit.vars = self.unit.vars, {}
            self.section(self.one_var)
            local.update(self.unit.vars)
            self.unit.vars = keep
        self.unit.functions[n] = (proc, params, local, self.block())
        self.unit.given[n] = given          # the values it hands back
        self.accept(";")

    # -- statements --------------------------------------------------------------------------------------------------------------
    def block(self):
        self.expect("begin")
        out = []
        while not self.at("end"):
            if self.t.kind == "eof":
                raise NtslError(f"line {self.t.line}: the text ends inside a block")
            if self.accept(";"):
                continue
            out.append(self.statement())
        self.take()
        return ("block", out)

    def statement(self):
        t = self.t
        if self.at("begin"):
            return self.block()
        if self.accept("if"):
            c = self.expr()
            self.expect("then")
            a = ("block", []) if self.at(";", "else", "end") else self.statement()
            if self.at(";") and self.ahead().low == "else":
                self.take()
            b = None
            if self.accept("else"):
                b = ("block", []) if self.at(";", "end") else self.statement()
            return ("if", c, a, b)
        if self.accept("for"):
            v = self.name()
            self.expect(":=")
            a, down = self.expr(), self.at("downto")
            if not down:
                self.expect("to")
            else:
                self.take()
            b = self.expr()
            self.expect("do")
            return ("for", v, a, b, down, self.statement())
        if self.accept("while"):
            c = self.expr()
            self.expect("do")
            return ("while", c, self.statement())
        if self.accept("repeat"):
            out = []
            while not self.at("until"):
                if self.t.kind == "eof":
                    raise NtslError(f"line {self.t.line}: the text ends inside a loop")
                if not self.accept(";"):
                    out.append(self.statement())
            self.take()
            return ("repeat", ("block", out), self.expr())
        if self.accept("break"):
            return ("break",)
        if self.accept("continue"):
            return ("continue",)
        if self.accept("exit"):
            return ("exit",)
        if t.kind == "id" and t.low not in KEYWORDS:
            e = self.postfix(self.primary())
            if self.accept(":="):
                return ("set", e, self.expr(), t.line)
            if self.at("=") and e[0] in ("name", "back"):       # published by hand: the language wants :=
                raise NtslError(f"line {t.line}: '=' in place of ':='")
            return ("do", e, t.line)
        raise NtslError(f"line {t.line}: a statement does not start with {t.text[:30]!r}")

    # -- expressions -------------------------------------------------------------------------------------------------------------
    def expr(self):
        e = self.conj()
        while self.at("or", "xor"):
            op = self.take().low
            e = ("bin", op, e, self.conj())
        return e

    def conj(self):
        e = self.neg()
        while self.at("and"):
            self.take()
            e = ("bin", "and", e, self.neg())
        return e

    def neg(self):
        if self.accept("not"):
            return ("not", self.neg())
        return self.compare()

    def compare(self):
        e = self.add()
        while self.at("=", "<>", "<", ">", "<=", ">="):
            op = self.take().text
            e = ("bin", {"=": "==", "<>": "!="}.get(op, op), e, self.add())
        return e

    def add(self):
        e = self.mul()
        while self.at("+", "-"):
            op = self.take().text
            e = ("bin", op, e, self.mul())
        return e

    def mul(self):
        e = self.sign()
        while self.at("*", "/", "div", "mod"):
            op = self.take().low
            e = ("bin", op, e, self.sign())
        return e

    def sign(self):
        if self.accept("-"):
            return ("neg", self.sign())
        if self.accept("+"):
            return self.sign()
        if self.at("not"):
            return self.neg()
        return self.postfix(self.primary())

    def primary(self):
        t = self.take()
        if t.kind == "num":
            return ("num", t.text)
        if t.kind == "str":
            return ("str", t.text[1:-1])
        if t.text == "(":
            e = self.expr()
            self.expect(")")
            return ("par", e)
        if t.low in ("true", "false"):
            return ("bool", t.low == "true")
        if t.kind == "id" and (t.low not in KEYWORDS or t.low == "mod" and self.at("(")):
            n = NAMES.get(t.text.lower(), t.text.lower())
            args = []
            called = self.accept("(")
            if called:
                while not self.at(")"):
                    args.append(self.expr())
                    if not self.accept(",") and not self.accept(";") and not self.at(")"):
                        raise NtslError(f"line {self.t.line}: ')' expected, {self.t.text[:30]!r} found")
                self.take()
            return ("name", n, args, called, t.line)
        raise NtslError(f"line {t.line}: an expression does not start with {t.text[:30]!r}")

    def postfix(self, e):
        while True:
            if self.at("["):
                self.take()
                k = self.expr()
                self.expect("]")
                e = ("back", e, k)
            elif self.at("|") and self.ahead(2).text == "|":
                self.take()
                e = ("line", e, self.expr())
                self.expect("|")
            else:
                return e


FENCE = re.compile(r"(?ms)^[ \t]*```[^\n]*\n(.*?)^[ \t]*```")
ORDER = re.compile(r"(?i)\b(buy|sellshort)(atmarket|stop|limit)\b|\bsendorder\b|\breverseposition\b")


def units(text: str) -> list:
    """the scripts of a file that send orders, each with its Python or its error"""
    parts = [p for p in FENCE.findall(text) if ORDER.search(p)] or [text]
    out, before = [], None
    for part in parts:
        ps = Parser(lex(part))
        while ps.t.kind != "eof":
            if not (ps.at("input", "var", "const", "begin", "function", "procedure", "initialization") or ps.declares()):
                ps.p += 1
                continue
            at = ps.p
            try:
                u = ps.script()
            except NtslError as e:
                u = ps.unit
                u.error = str(e)
                before = before or u.error
                if ps.p - at < 6:           # "INICIO DO CODIGO ***" was a word of the text, not the begin of a block
                    ps.inside = False
                ps.p = max(ps.p, at + 1)
                # a block inside a script that failed is no script: go on at the next declaration
                while ps.t.kind != "eof" and not (ps.at("input", "var", "const") or ps.declares() or not ps.inside and ps.at("begin")):
                    ps.p += 1
            text_of = " ".join(t.text for t in ps.toks[at:ps.p])
            u.orders = len(ORDER.findall(text_of))
            if u.orders:
                if not u.error:
                    try:
                        u.source = Writer(u).write()
                    except NtslError as e:
                        u.error = str(e) if before is None else f"{before}; then {e}"        # what was declared before it is lost
                out.append(u)
                before = None
    return out


class Writer:
    """the Python of one script"""

    def __init__(self, u: Unit):
        self.u, self.names, self.sites, self.made, self.local, self.loops = u, {}, 0, [], None, set()
        for n, e in list(u.inputs.items()):
            if e[0] == "name" and e[1] in SERIES and not e[2]:       # an input that names a price series
                u.alias[n] = e[1]
                del u.inputs[n]
        self.fixed = set(u.inputs) | set(u.consts)
        self.kept, self.zeroed = set(), set()        # variables with a past; those of them that start each bar at zero
        for s in [*u.body, *u.first]:
            self.look(s)

    # -- which variables are series ----------------------------------------------------------------------------------------------
    def look(self, x):
        if isinstance(x, tuple) and x:
            if x[0] == "back" and x[1][0] == "name" and x[1][1] in self.u.vars and not x[1][3]:
                self.kept.add(x[1][1])
                self.zeroed.add(x[1][1])
            if x[0] == "name" and x[1] in OF_SERIES and x[2]:
                k = OF_SERIES[x[1]][0]
                if k < len(x[2]):
                    for n in self.names_in(x[2][k]):
                        if n in self.u.vars:
                            self.kept.add(n)
            for y in x:
                self.look(y)
        elif isinstance(x, list):
            for y in x:
                self.look(y)

    def names_in(self, x) -> set:
        if isinstance(x, tuple) and x:
            s = {x[1]} if x[0] == "name" else set()
            for y in x[1:]:
                s |= self.names_in(y)
            return s
        return set().union(*map(self.names_in, x)) if isinstance(x, list) and x else set()

    # -- the program -------------------------------------------------------------------------------------------------------------
    def write(self) -> str:
        u, head, body = self.u, [], []
        for n, e in [*u.consts.items(), *u.inputs.items()]:
            head.append(f"v_{n} = {self.ex(e)}")
        scalars = []
        for n, (kind, start) in u.vars.items():
            zero = {"int": "0", "float": "0.0", "bool": "False", "str": "''", "series": "0.0"}[kind]
            if n in self.fixed:
                continue
            if n in self.kept:
                head.append(f"v_{n} = [{zero}] * SIZE")
            else:
                head.append(f"v_{n} = {self.ex(start) if start else zero}")
                scalars.append(n)
        for n, (kind, (a, b)) in u.arrays.items():
            zero = {"int": "0", "float": "0.0", "bool": "False", "str": "''", "series": "0.0"}[kind]
            head.append(f"a_{n} = Array({self.ex(a)}, {self.ex(b)}, {zero})")
        for n, (proc, params, local, block) in u.functions.items():
            body += self.function(n, proc, params, local, block)
        if u.first:
            body += ["def first(i):", *self.shared(scalars)] + self.stmts(u.first, 1)
        body += ["def flow(i):", *self.shared(scalars)]
        body += [f"    v_{n}[i] = {'False' if u.vars[n][0] == 'bool' else '0.0'}" for n in sorted(self.zeroed) if u.vars[n][0] != "str"]
        body += [f"    v_{n}[i] = v_{n}[i - 1]" for n in sorted(self.kept - self.zeroed)]
        body += self.stmts(u.body, 1)
        return "\n".join([*head, *self.made, *body, ""])

    def shared(self, scalars) -> list:
        names = ["v_" + n for n in scalars] + ["v_" + n for n in self.fixed]
        return ["    global " + ", ".join(sorted(names))] if names else []

    def function(self, n, proc, params, local, block) -> list:
        if any(k == "series" for _, k in params):
            raise NtslError(f"function {n} takes a series")
        self.local = {x: k for x, k in params} | {x: k for x, (k, _) in local.items()} | {n: "float", "result": "float"}
        out = [f"def f_{n}(i{''.join(', l_' + x for x, _ in params)}):", f"    l_{n} = l_result = 0.0"]
        out += [f"    l_{x} = {'False' if k == 'bool' else 0}" for x, (k, _) in local.items()]
        if self.u.given[n]:
            out[0] = out[0].replace("):", ", to=()):")
            out += ["    try:", *self.stmts([block], 2), f"        return l_{n} or l_result", "    finally:", "        hand(globals(), locals(), to)"]
        else:
            out += self.stmts([block], 1) + [f"    return l_{n} or l_result"]
        self.local = None
        return out

    def stmts(self, xs, d) -> list:
        out = []
        for x in xs:
            out += self.stmt(x, d)
        return out or ["    " * d + "pass"]

    def stmt(self, x, d) -> list:
        pad, kind = "    " * d, x[0]
        if kind == "block":
            return self.stmts(x[1], d)
        if kind == "if":
            out = [f"{pad}if {self.ex(x[1])}:", *self.stmts([x[2]], d + 1)]
            return out + ([f"{pad}else:", *self.stmts([x[3]], d + 1)] if x[3] else [])
        if kind == "for":
            v, a, b, step = self.target(("name", x[1], [], False, 0))[0], self.ex(x[2]), self.ex(x[3]), "-1" if x[4] else "1"
            w = f"k{d}"
            return [f"{pad}for {w} in range(int({a}), int({b}) {'- 1' if x[4] else '+ 1'}, {step}):", f"{pad}    {v} = {w}", *self.stmts([x[5]], d + 1)]
        if kind == "while":
            return [f"{pad}n{d} = 0", f"{pad}while {self.ex(x[1])}:", *self.stmts([x[2]], d + 1), f"{pad}    n{d} += 1", f"{pad}    if n{d} > 100000: raise Endless('a while loop does not end')"]
        if kind == "repeat":
            return [f"{pad}for n{d} in range(100000):", *self.stmts([x[1]], d + 1), f"{pad}    if {self.ex(x[2])}: break"]
        if kind in ("break", "continue"):
            return [pad + kind]
        if kind == "exit":
            return [pad + "return" + (" 0.0" if self.local else "")]
        if kind == "set":
            to, how = self.target(x[1])
            v = self.ex(x[2])
            return [f"{pad}{to} = " + {"int": f"whole({v})", "bool": f"bool({v})"}.get(how, v)]
        return [pad + self.command(x[1], x[2])]

    def target(self, e) -> tuple:
        if e[0] == "back" and e[1][0] == "name":
            n = e[1][1]
            if n in self.u.arrays:
                return f"a_{n}[{self.ex(e[2])}]", self.u.arrays[n][0]
            if n in self.kept:
                return f"v_{n}[i - int({self.ex(e[2])})]", self.u.vars[n][0]
        if e[0] == "name" and not e[3]:
            n = e[1]
            for alt in (n, *(k for k, v in NAMES.items() if v == n)):       # a variable of the script may carry the Portuguese name of a series
                if self.local is not None and alt in self.local:
                    return f"l_{alt}", self.local[alt]
                if alt in self.u.vars:
                    return (f"v_{alt}[i]" if alt in self.kept else f"v_{alt}"), self.u.vars[alt][0]
                if alt in self.fixed:
                    return f"v_{alt}", "float"
        raise NtslError(f"line {e[4] if e[0] == 'name' else '?'}: nothing to assign to: {e[1] if e[0] == 'name' else e[0]}")

    def command(self, e, line) -> str:
        if e[0] != "name":
            return "pass"
        n, args = e[1], [a for a in e[2]]
        if n in self.u.functions:
            return self.ex(e)
        if n in SIDES:
            side, kind = SIDES[n]
            a = [self.ex(v) for v in args]
            if kind == 0:
                return f"M.order({side!r}, 0, None, None, {a[0] if a else None})"
            if not a:
                raise NtslError(f"line {line}: {n} without a price")
            if kind == 1:
                return f"M.order({side!r}, 1, None, {a[0]}, {a[1] if len(a) > 1 else None})"
            return f"M.order({side!r}, 2, {a[0]}, {a[1] if len(a) > 1 else None}, {a[2] if len(a) > 2 else None})"
        if n == "sendorder" and len(args) == 5:
            a = [self.ex(v) for v in args]
            return f"M.send({', '.join(a)})"
        if n in ("cancelpendingorders", "closeposition", "reverseposition"):
            return CALLS[n]
        if n in SHOWS or re.fullmatch(r"plot\d+|setplot\w+", n):
            return "pass"
        self.ex(e)          # an unknown name is named
        return "pass"

    # -- expressions at bar i ----------------------------------------------------------------------------------------------------
    def ex(self, e, j="i") -> str:
        kind = e[0]
        if kind == "num":
            return str(float(e[1])) if "." in e[1] else str(int(e[1]))
        if kind == "str":
            return repr(e[1])
        if kind == "bool":
            return str(e[1])
        if kind == "par":
            return f"({self.ex(e[1], j)})"
        if kind == "neg":
            return f"(-{self.ex(e[1], j)})"
        if kind == "not":
            return f"(not {self.ex(e[1], j)})"
        if kind == "bin":
            a, b = self.ex(e[2], j), self.ex(e[3], j)
            if e[1] == "/":
                return f"{a} / {b}" if e[3][0] == "num" and float(e[3][1]) else f"ratio({a}, {b})"
            if e[1] in ("div", "mod"):
                return f"{'quotient' if e[1] == 'div' else 'rest'}({a}, {b})"
            return f"(bool({a}) != bool({b}))" if e[1] == "xor" else f"({a} {e[1]} {b})"
        if kind == "back":
            k = self.ex(e[2], j)
            if e[1][0] == "name" and not e[1][3] and e[1][1] in self.u.arrays:
                return f"a_{e[1][1]}[{k}]"
            if e[1][0] == "back":       # x[1][1] of an array of a series is not in the language: look further back
                return self.ex(("back", e[1][1], ("bin", "+", e[1][2], e[2])), j)
            return self.past(e[1], f"{j} - {k}" if k.isdigit() and int(k) <= 100 else f"{j} - past({k}, {j})", j)
        return self.past(e, j, j)

    def past(self, e, at, j) -> str:
        """the value of a name or an indicator at bar `at`"""
        line = "0"
        if e[0] == "line":
            line, e = self.ex(e[2], j), e[1]
            if e[0] == "back":          # Study(9)[1]|0|
                return self.past(("line", e[1], ("num", "0")) if line == "0" else ("line", e[1], ("raw", line)), f"{at} - past({self.ex(e[2], j)}, {j})", j)
        if e[0] == "raw":
            return e[1]
        if e[0] == "par":
            if e[1][0] in ("name", "line", "par"):
                return self.past(e[1], at, j)
            return self.ex(e[1], f"({at})")
        if e[0] != "name":
            if e[0] == "back":
                return self.ex(e, f"({at})")
            raise NtslError(f"brackets after {e[0]}")
        n, args, called, ln = self.mean(e)[1:]
        if not called:
            for alt in (n, *(k for k, v in NAMES.items() if v == n)):
                if self.local is not None and alt in self.local:
                    return f"l_{alt}"
                if alt in self.kept:
                    return f"v_{alt}[{at}]"
                if alt in self.fixed or alt in self.u.vars:
                    return f"v_{alt}"
                if alt in self.u.arrays:
                    raise NtslError(f"line {ln}: array {alt} without an index")
                if alt in self.u.alias:
                    n = self.u.alias[alt]
        if n in self.u.functions:
            f = self.u.functions[n]
            if len(args) != len(f[1]):
                raise NtslError(f"line {ln}: {n} takes {len(f[1])} values")
            to = []
            for (x, _), a in zip(f[1], args):
                if x in self.u.given[n]:
                    where = self.target(a)[0]
                    if not where.startswith("v_") or self.local is not None:
                        raise NtslError(f"line {ln}: {n} hands a value back to something else than a variable of the script")
                    to.append(f"('l_{x}', '{where.split('[')[0]}', {'i' if '[' in where else None})")
            return f"f_{n}({', '.join([at, *(self.ex(a, j) for a in args), *([f'to=({', '.join(to)},)'] if to else [])])})"
        if n in SERIES:
            if args:
                raise NtslError(f"line {ln}: {n} of another asset or bar")
            return f"{SERIES[n]}[{at}]"
        if n in VIRTUAL:
            return VIRTUAL[n].replace("{j}", at)
        if n in CLOCK:
            return f"{CLOCK[n]}[{at}]"
        if n in STATE:
            return STATE[n] if at == j else f"M.was({n!r}, {at})"
        if n in CALLS:
            return CALLS[n]
        if n in RESULT:
            how, usual = RESULT[n]
            return how.format(self.ex(args[0], j) if args else usual)
        if n in CONSTANTS:
            return CONSTANTS[n]
        if n.startswith(("cl", "psd", "feed", "tp")) and not args:       # a color, a pen, an exchange, a place on the chart
            return "0"
        if n in DAYS:
            return f"M.day({n[-1]!r}, {DAYS[n]!r}, {self.ex(args[0], j) if args else 0}, {at})"
        if n in MATH and not (n == "round" and len(args) == 2):
            a = [self.ex(x, at if at != j else j) for x in args]
            a += OPTIONAL.get(n, [])[: max(0, MATH[n].count("{") - len(a))]
            if MATH[n].count("{") and len(a) <= max(int(x) for x in re.findall(r"\{(\d)\}", MATH[n])):
                raise NtslError(f"line {ln}: {n} with {len(args)} values")
            return "(" + MATH[n].format(*a) + ")"
        if n == "round":
            return f"round({self.ex(args[0], j)}, int({self.ex(args[1], j)}))"
        if n in OF_SERIES:
            return self.of_series(n, args, at, j, ln)
        from . import ntsl_studies
        if NO_DATA.search(n) and n not in ntsl_studies.STUDIES:
            raise NtslError(f"line {ln}: {n} is not in price bars")
        if n not in ntsl_studies.STUDIES:
            raise NtslError(f"line {ln}: {n} is not known")
        return f"M.study({n!r}, {line}, ({''.join(self.ex(a, j) + ', ' for a in args)}))[{at}]"

    def mean(self, e):
        """names of averages that are not the platform's own: Average(series, n[, kind]), VMASimple(n, series)"""
        if e[0] == "name" and e[2] and e[1] not in self.u.functions:
            if e[1] == "average" and len(e[2]) > 1:
                return ("name", "mediaexp" if "exp" in str(e[2][2:]).lower() else "media", [e[2][1], e[2][0]], *e[3:])
            if e[1] == "vmasimple":
                return ("name", "media", *e[2:])
        return e

    def of_series(self, n, args, at, j, ln) -> str:
        where, how_many = OF_SERIES[n]
        if len(args) == 2 and where == 1 and args[1][0] == "num" and args[0][0] != "num":       # Media(Close, 9): the other way round
            args = [args[1], args[0]]
        if len(args) <= where:
            raise NtslError(f"line {ln}: {n} without a series")
        series, number = args[where], self.ex(args[how_many], j) if how_many is not None and len(args) > how_many else "1"
        self.sites += 1
        site, values = self.sites, []
        try:
            vec = self.vector(series, values)
        except NtslError:
            vec = None
        if vec is not None:
            self.made.append(f"def s_{site}({', '.join(f'q{k}' for k in range(len(values)))}): return {vec}")
            return f"M.over({n!r}, {number}, {site}, ({''.join(v + ', ' for v in values)}), s_{site})[{at}]"
        if n not in CARRIED:
            raise NtslError(f"line {ln}: {n} of a variable")
        if self.local is not None:
            raise NtslError(f"line {ln}: {n} of a value inside a function")
        return f"M.carried({n!r}, {number}, {site}, lambda j: {self.ex(series, 'j')}, {at})"

    # -- expressions over all bars at once ---------------------------------------------------------------------------------------
    def vector(self, e, values) -> str:
        """numpy code of a series that rests on prices alone; the plain numbers in it become the values q0, q1 ..."""
        kind = e[0]
        if kind == "num":
            return e[1].lstrip("0") or "0" if "." not in e[1] else e[1]
        if kind == "par":
            return f"({self.vector(e[1], values)})"
        if kind == "neg":
            return f"(-{self.vector(e[1], values)})"
        if kind == "bin" and e[1] in ("+", "-", "*"):
            return f"({self.vector(e[2], values)} {e[1]} {self.vector(e[3], values)})"
        if kind == "bin" and e[1] == "/":
            return f"ratios({self.vector(e[2], values)}, {self.vector(e[3], values)})"
        if kind == "back":
            return f"shifted({self.vector(e[1], values)}, {self.scalar(e[2], values)})"
        line = "0"
        if kind == "line":
            line, e = self.scalar(e[2], values), e[1]
            if e[0] == "back":
                return f"shifted({self.vector(('line', e[1], ('raw', line)), values)}, {self.scalar(e[2], values)})"
        if e[0] == "raw":
            return e[1]
        if e[0] != "name":
            raise NtslError("no vector")
        n, args, called, ln = self.mean(e)[1:]
        if not called and (n in self.fixed or self.local is not None and n in self.local):
            return self.scalar(e, values)
        n = self.u.alias.get(n, n)
        if n in self.u.vars or n in self.u.functions or n in self.u.arrays or n in STATE:
            raise NtslError("no vector")
        if n in SERIES:
            return "n" + SERIES[n]
        if n in VIRTUAL:
            return re.sub(r"([OHLC])\[\{j\}\]", r"n\1", VIRTUAL[n])
        if n == "abs" and args:
            return f"abs({self.vector(args[0], values)})"
        if n in OF_SERIES:
            where, how_many = OF_SERIES[n]
            if len(args) <= where:
                raise NtslError("no vector")
            return f"M.over_now({n!r}, {self.scalar(args[how_many], values) if how_many is not None else 1}, {self.vector(args[where], values)})"
        from . import ntsl_studies
        if n in ntsl_studies.STUDIES:
            return f"M.study_now({n!r}, {line}, ({''.join(self.scalar(a, values) + ', ' for a in args)}))"
        raise NtslError("no vector")

    def scalar(self, e, values) -> str:
        if e[0] == "raw":
            return e[1]
        values.append(self.ex(e))
        return f"q{len(values) - 1}"
