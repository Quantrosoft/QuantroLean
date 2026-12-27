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
"""The R language as far as trading scripts use it: a reader and an evaluator, written from the language's public description.

`parse(text)` gives the statements of a file, `Interp().run(text)` works them out one after the other. A script is only ever
interpreted here: it reaches no file, no network and no other program, because no such function exists in it.

Values: `None` is NULL, `V` a vector (numbers, logicals and texts, NA as nan or None) whose attributes make it a matrix, a
factor, a date or a time series ("index", seconds UTC), `L` a list or a data frame, `Closure` a function of the script,
`Lang` unevaluated code. Functions of this file's table are Python functions behind a signature (`fn`).
A name nobody defines raises `RError`, as in R; `Interp.run` notes the statement and goes on with the next, as a console does."""
from __future__ import annotations

import math
import re

import numpy as np

from .cputime import spent


class RError(Exception):
    """what R answers with an error"""


class _Break(Exception):
    pass


class _Next(Exception):
    pass


class _Return(Exception):
    def __init__(self, env, value):
        self.env, self.value = env, value


# --- reading -----------------------------------------------------------------------------------------------------------------------

class Node:
    __slots__ = ()


class Const(Node):
    __slots__ = ("value",)

    def __init__(self, value):
        self.value = value


class Sym(Node):
    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name


class Call(Node):
    __slots__ = ("fn", "args")

    def __init__(self, fn, args):
        self.fn, self.args = fn, args       # args: [name or None, node or None (left out)]


class Fun(Node):
    __slots__ = ("params", "body")

    def __init__(self, params, body):
        self.params, self.body = params, body


TOKEN = re.compile(r"""
    (?P<ws>[ \t\r\f\u00a0]+|\#[^\n]*) | (?P<nl>\n) |
    (?P<num>0[xX][0-9a-fA-F]+L?|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[Li]?) |
    (?P<raw>[rR]"\((?:.|\n)*?\)") |
    (?P<str>"(?:[^"\\]|\\.|\\\n)*"|'(?:[^'\\]|\\.|\\\n)*') | (?P<tick>`[^`]*`) |
    (?P<name>(?:[^\W\d_]|\.(?!\d))[\w.]*) |
    (?P<op><<-|->>|%[^%\n]*%|:::|\[\[|<-|->|\|>|<=|>=|==|!=|&&|\|\||::|:=|[-+*/^<>=!&|~?:$@(){}\[\],;\\])
""", re.X | re.S)
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


def _text(raw: str) -> str:
    def one(m):
        c = m[1]
        return chr(int(c[1:].strip("{}"), 16)) if c[0] in "xuU" and len(c) > 1 else ESCAPES.get(c, c)
    return re.sub(r"\\(x[0-9a-fA-F]{1,2}|u\{?[0-9a-fA-F]{1,4}\}?|U\{?[0-9a-fA-F]{1,8}\}?|.|\n)", one, raw[1:-1], flags=re.S)


def tokens(text: str) -> list:
    """(kind, value, line); an end of line counts only where no round or square bracket is open"""
    out, i, line, open_ = [], 0, 1, []
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    while i < len(text):
        m = TOKEN.match(text, i)
        if m is None:
            raise RError(f"unexpected input {text[i]!r} in line {line}")
        kind, s = m.lastgroup, m[0]
        i, line0 = m.end(), line
        line += s.count("\n")
        if kind == "ws":
            continue
        if kind == "nl":
            if not open_ or open_[-1] == "{":
                out.append(("nl", "\n", line0))
            continue
        if kind == "op":
            if s == "]" and open_ and open_[-1] == "[[" and text[i:i + 1] == "]":
                i, s = i + 1, "]]"
            if s in ("(", "[", "[[", "{"):
                open_.append(s)
            elif s in (")", "]", "]]", "}") and open_:
                open_.pop()
        elif kind == "str":
            s = _text(s)
        elif kind == "raw":
            kind, s = "str", s[3:-2]
        elif kind == "tick":
            kind, s = "name", s[1:-1]
            out.append(("sym", s, line0))
            continue
        out.append((kind, s, line0))
    out.append(("end", "", line))
    return out


INFIX = {"?": (1, 2), "=": (5, 4), "<-": (10, 9), "<<-": (10, 9), ":=": (10, 9), "->": (15, 16), "->>": (15, 16), "~": (20, 21), "||": (25, 26), "|": (25, 26),
         "&&": (30, 31), "&": (30, 31), "==": (40, 41), "!=": (40, 41), "<": (40, 41), ">": (40, 41), "<=": (40, 41), ">=": (40, 41), "+": (45, 46), "-": (45, 46),
         "*": (50, 51), "/": (50, 51), "|>": (55, 56), ":": (60, 61), "^": (71, 64)}
CONSTANTS = {"TRUE": ("l", 1.0), "FALSE": ("l", 0.0), "NA": ("l", math.nan), "NA_real_": ("d", math.nan), "NA_integer_": ("i", math.nan), "NaN": ("d", math.nan), "Inf": ("d", math.inf)}


class Parser:
    def __init__(self, text: str):
        self.t, self.i = tokens(text), 0

    def peek(self):
        return self.t[self.i]

    def take(self, op=None):
        k = self.t[self.i]
        if op is not None and (k[0] != "op" or k[1] != op):
            raise RError(f"unexpected {k[1]!r} in line {k[2]}, {op!r} expected")
        self.i += 1
        return k

    def lines(self):
        while self.peek()[0] == "nl" or self.peek()[:2] == ("op", ";"):
            self.i += 1

    def program(self) -> list:
        """[(line, node)]; a statement that cannot be read ends the file there (`self.broken`)"""
        out, self.broken = [], None
        self.lines()
        while self.peek()[0] != "end":
            line = self.peek()[2]
            try:
                out.append((line, self.expr(0)))
                k = self.peek()
                if k[0] not in ("nl", "end") and k[:2] != ("op", ";"):
                    raise RError(f"unexpected {k[1]!r} in line {k[2]}")
            except RError as e:
                self.broken = str(e)
                break
            self.lines()
        return out

    def is_op(self, *ops):
        k = self.peek()
        return k[0] == "op" and k[1] in ops

    def word(self, w):
        k = self.peek()
        return k[0] == "name" and k[1] == w

    def expr(self, least):
        while self.peek()[0] == "nl":
            self.i += 1
        left = self.prefix()
        while True:
            k = self.peek()
            if k[0] != "op":
                return left
            op = k[1]
            if op in ("(", "[", "[["):
                if least > 80:
                    return left
                self.i += 1
                args = self.args({"(": ")", "[": "]", "[[": "]]"}[op])
                left = Call(left, args) if op == "(" else Call(Sym(op), [(None, left), *args])
                continue
            if op in ("$", "@"):
                self.i += 1
                n = self.peek()
                if n[0] in ("name", "sym", "str"):
                    self.i += 1
                    right = Const(chars([n[1]]))
                elif n[:2] == ("op", "("):
                    self.i += 1
                    right = self.expr(0)
                    self.take(")")
                else:
                    raise RError(f"unexpected {n[1]!r} in line {n[2]}")
                left = Call(Sym(op), [(None, left), (None, right)])
                continue
            if op in ("::", ":::"):
                self.i += 1
                left = Sym(self.take()[1])
                continue
            bind = (55, 56) if op[0] == "%" else INFIX.get(op)
            if bind is None or bind[0] < least:
                return left
            self.i += 1
            right = self.expr(bind[1])
            if op in ("->", "->>"):
                left = Call(Sym("<-" if op == "->" else "<<-"), [(None, right), (None, left)])
            elif op == "|>" and isinstance(right, Call):
                left = Call(right.fn, [(None, left), *right.args])
            else:
                left = Call(Sym("<-" if op == "=" else op), [(None, left), (None, right)])

    def prefix(self):
        kind, s, line = self.take()
        if kind == "num":
            whole = s[-1] == "L"
            s = s.rstrip("Li")
            return Const(V(np.array([float(int(s, 16)) if s[:2].lower() == "0x" else float(s)]), "i" if whole else "d"))
        if kind == "str":
            return Const(chars([s]))
        if kind == "sym":
            return Sym(s)
        if kind == "name":
            if s in CONSTANTS:
                return Const(V(np.array([CONSTANTS[s][1]]), CONSTANTS[s][0]))
            if s == "NULL":
                return Const(None)
            if s == "NA_character_":
                return Const(chars([None]))
            if s == "function":
                return self.function()
            if s == "if":
                self.take("(")
                cond = self.expr(0)
                self.take(")")
                args = [(None, cond), (None, self.expr(3))]
                at = self.i
                while self.peek()[0] == "nl":
                    self.i += 1
                if self.word("else"):
                    self.i += 1
                    args.append((None, self.expr(3)))
                else:
                    self.i = at
                return Call(Sym("if"), args)
            if s == "for":
                self.take("(")
                name = self.take()[1]
                if self.take()[1] != "in":
                    raise RError(f"'in' expected in line {line}")
                seq = self.expr(0)
                self.take(")")
                return Call(Sym("for"), [(None, Sym(name)), (None, seq), (None, self.expr(3))])
            if s == "while":
                self.take("(")
                cond = self.expr(0)
                self.take(")")
                return Call(Sym("while"), [(None, cond), (None, self.expr(3))])
            if s == "repeat":
                return Call(Sym("while"), [(None, Const(V(np.array([1.0]), "l"))), (None, self.expr(3))])
            if s in ("break", "next"):
                return Call(Sym(s), [])
            return Sym(s)
        if kind == "op":
            if s == "(":
                e = self.expr(0)
                self.take(")")
                return Call(Sym("("), [(None, e)])
            if s == "{":
                body = []
                self.lines()
                while not self.is_op("}"):
                    body.append((None, self.expr(0)))
                    k = self.peek()
                    if k[0] != "nl" and k[:2] not in (("op", ";"), ("op", "}")):
                        raise RError(f"unexpected {k[1]!r} in line {k[2]}")
                    self.lines()
                self.take("}")
                return Call(Sym("{"), body)
            if s in ("-", "+"):
                return Call(Sym(s), [(None, self.expr(62))])
            if s == "!":
                return Call(Sym("!"), [(None, self.expr(35))])
            if s in ("~", "?"):
                return Call(Sym(s), [(None, self.expr(21))])
            if s == "\\":
                return self.function()
        raise RError(f"unexpected {s!r} in line {line}")

    def function(self):
        self.take("(")
        params = []
        while not self.is_op(")"):
            name = self.take()[1]
            default = None
            if self.is_op("="):
                self.i += 1
                default = self.expr(6)
            params.append((name, default))
            if self.is_op(","):
                self.i += 1
        self.take(")")
        return Fun(params, self.expr(3))

    def args(self, end):
        out = []
        while True:
            if self.is_op(end):
                self.i += 1
                return out
            if self.is_op(","):
                self.i += 1
                out.append((None, None))
                if self.is_op(end) and end != ")":
                    pass
                continue
            k, after = self.peek(), self.t[self.i + 1]
            if k[0] in ("name", "str", "sym") and after[:2] == ("op", "="):
                self.i += 2
                out.append((k[1], None if self.is_op(",", end) else self.expr(6)))
            else:
                out.append((None, self.expr(6)))
            if self.is_op(","):
                self.i += 1
                if self.is_op(end) and end != ")":
                    out.append((None, None))
            elif not self.is_op(end):
                k = self.peek()
                raise RError(f"unexpected {k[1]!r} in line {k[2]}")


def parse(text: str):
    p = Parser(text)
    return p.program(), p.broken


# --- values ------------------------------------------------------------------------------------------------------------------------

class V:
    """a vector: `v` the values (float, or object for texts), `k` the kind (l logical, i whole, d number, s text), `a` attributes: names, dim, cols, rows, class, index, levels"""
    __slots__ = ("v", "k", "a")

    def __init__(self, v, k="d", a=None):
        self.v, self.k, self.a = v, k, a or {}

    def __len__(self):
        return len(self.v)

    @property
    def dim(self):
        return self.a.get("dim")

    @property
    def index(self):
        return self.a.get("index")

    def table(self):
        """the values as rows and columns"""
        n, k = self.dim or (len(self.v), 1)
        return self.v.reshape((k, n)).T


class L:
    """a list; `a`: class, rows"""
    __slots__ = ("v", "names", "a")

    def __init__(self, v=(), names=None, a=None):
        self.v, self.names, self.a = list(v), list(names) if names is not None else None, a or {}

    def __len__(self):
        return len(self.v)

    @property
    def frame(self):
        return "data.frame" in self.a.get("class", ())

    def get(self, name, default=None):
        return self.v[self.names.index(name)] if self.names and name in self.names else default

    def put(self, name, value):
        if self.names is None:
            self.names = [""] * len(self.v)
        if name in self.names:
            self.v[self.names.index(name)] = value
        else:
            self.v.append(value)
            self.names.append(name)


class Lang:
    __slots__ = ("node",)

    def __init__(self, node):
        self.node = node


class Env:
    __slots__ = ("vars", "up", "call", "fn", "args", "calls", "a")

    def __init__(self, up=None):
        self.vars, self.up, self.call, self.fn, self.args, self.calls, self.a = {}, up, None, None, (), None, {}

    def find(self, name):
        e = self
        while e is not None:
            if name in e.vars:
                return e
            e = e.up
        return None


class Closure:
    __slots__ = ("params", "body", "env", "a")

    def __init__(self, params, body, env):
        self.params, self.body, self.env, self.a = params, body, env, {}


class Promise:
    __slots__ = ("node", "env", "value", "done")

    def __init__(self, node, env):
        self.node, self.env, self.value, self.done = node, env, None, False


MISSING = object()


class Builtin:
    __slots__ = ("name", "formals", "f", "special")

    def __init__(self, name, formals, f, special=False):
        self.name, self.formals, self.f, self.special = name, formals, f, special


TABLE: dict = {}
SILENT: set = set()     # functions that only show, store or test: they answer NULL


def fn(signature: str, *others, special=False):
    """the decorator of a function of the table: "name(a, b=, ...)"; a parameter with "=" may be left out (then `None` or the Python default)"""
    name, _, rest = signature.partition("(")
    formals = [p.strip() for p in rest.rstrip(")").split(",") if p.strip()]

    def add(f):
        b = Builtin(name, formals, f, special)
        for n in (name, *others):
            TABLE[n] = b
        return f
    return add


def bind(formals, args, who):
    """R's matching: exact names, then beginnings of names (before ...), then by place; -> values by name and the rest for ..."""
    names = [f.rstrip("=") for f in formals]
    got, rest, dots = {}, [], names.index("...") if "..." in names else None
    for name, value in args:
        if name and name in names and name != "..." and name not in got:
            got[name] = value
        else:
            rest.append((name, value))
    left = []
    for name, value in rest:
        if name:
            hits = [n for n in (names if dots is None else names[:dots]) if n not in got and n.startswith(name)]
            if len(hits) == 1:
                got[hits[0]] = value
                continue
        left.append((name, value))
    free = [n for n in names if n not in got]
    more = []
    for name, value in left:
        if name is None or name == "":
            while free and free[0] in got:
                free.pop(0)
            if free and free[0] != "...":
                got[free.pop(0)] = value
                continue
        if dots is None:
            raise RError(f"unused argument in {who}")
        more.append((name, value))
    return got, more


# small makers and readers

def num(x, k="d", **a):
    return V(np.atleast_1d(np.asarray(x, float)), k, a)


def lgl(x, **a):
    return V(np.atleast_1d(np.asarray(x, float)), "l", a)


def chars(x, **a):
    v = np.empty(len(x), object)
    v[:] = list(x)
    return V(v, "s", a)


TRUE, FALSE = lgl(True), lgl(False)


def text_of(x: float, digits=15) -> str:
    if x is None or x != x:
        return "NA"
    if math.isinf(x):
        return "Inf" if x > 0 else "-Inf"
    if x == int(x) and abs(x) < 1e15:
        return "%.15g" % x if abs(x) < 1e5 or x % 100000 else ("%d" % x if len("%d" % x) <= 5 else re.sub(r"\.?0*e", "e", "%.14e" % x).replace("e+0", "e+0"))
    return f"{x:.{digits}g}"


DAY = 86400


def as_text(x) -> np.ndarray:
    if x is None:
        return np.empty(0, object)
    if isinstance(x, L):
        return chars([deparse_value(q) if not isinstance(q, V) or len(q) != 1 else as_text(q)[0] for q in x.v]).v
    if isinstance(x, Lang):
        return chars([deparse(x.node)]).v
    if not isinstance(x, V):
        return chars(["<function>"]).v
    if x.k == "s":
        return x.v
    if "levels" in x.a:
        return chars([None if q != q else x.a["levels"][int(q) - 1] for q in x.v]).v
    cls = x.a.get("class", ())
    if "Date" in cls:
        return chars([None if q != q else str(np.datetime64(int(math.floor(q)), "D")) for q in x.v]).v
    if "POSIXct" in cls:
        whole = all(q != q or q % DAY == 0 for q in x.v)
        return chars([None if q != q else str(np.datetime64(int(q), "s")).replace("T", " ")[:10 if whole else 19] for q in x.v]).v
    if x.k == "l":
        return chars([None if q != q else "TRUE" if q else "FALSE" for q in x.v]).v
    return chars([None if q != q else text_of(q) for q in x.v]).v


def as_num(x) -> np.ndarray:
    if x is None:
        return np.empty(0)
    if isinstance(x, L):
        return np.array([float(as_num(q)[0]) if len(as_num(q)) == 1 else math.nan for q in x.v]) if not x.frame else np.concatenate([as_num(q) for q in x.v] or [np.empty(0)])
    if not isinstance(x, V):
        raise RError("not a number: " + type(x).__name__)
    if x.k != "s":
        return x.v

    def one(s):
        try:
            return float(s)
        except (TypeError, ValueError):
            return {"TRUE": 1.0, "FALSE": 0.0, "T": 1.0, "F": 0.0}.get(s, math.nan)
    return np.array([one(s) for s in x.v], float)


def one_num(x, default=None):
    v = as_num(x)
    return float(v[0]) if len(v) else default


def one_text(x, default=None):
    v = as_text(x)
    return v[0] if len(v) else default


def truth(x, default=False) -> bool:
    if x is None:
        return default
    v = as_num(x)
    if not len(v):
        raise RError("argument is of length zero")
    if v[0] != v[0]:
        raise RError("missing value where TRUE/FALSE needed")
    return bool(v[0])


def names_of(x):
    if isinstance(x, L):
        return x.names
    if isinstance(x, V):
        return x.a.get("cols") if x.index is not None else x.a.get("names")
    if isinstance(x, Env):
        return sorted(x.vars)
    return None


def is_xts(x):
    return isinstance(x, V) and x.index is not None


def series(t, x, cols=None, k="d"):
    """a time series of rows and columns"""
    x = np.asarray(x, object if k == "s" else float)
    x = x.reshape(len(t), -1) if len(t) else x.reshape(0, x.shape[1] if x.ndim == 2 else 1)
    return V(x.T.ravel(), k, {"dim": x.shape, "cols": list(cols) if cols is not None else None, "index": np.asarray(t, np.int64), "class": ["xts", "zoo"]})


def matrix(x, cols=None, rows=None, k="d"):
    x = np.asarray(x, object if k == "s" else float)
    return V(x.T.ravel(), k, {"dim": x.shape, "cols": cols, "rows": rows})


def frame(cols: dict, rows=None):
    n = max((len(v) for v in cols.values()), default=0)
    return L(cols.values(), cols.keys(), {"class": ["data.frame"], "rows": rows or [str(i + 1) for i in range(n)]})


ORDER = "lids"


def widest(ks):
    return ORDER[max((ORDER.index(k) for k in ks), default=2)]


def join(parts, names=None):
    """c() of plain vectors"""
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    if any(not isinstance(p, V) for p in parts):
        out, ns = [], []
        for p in parts:
            q = p.v if isinstance(p, L) else [p] if not isinstance(p, V) else [V(p.v[i:i + 1], p.k) for i in range(len(p))]
            out += q
            ns += (p.names or [""] * len(q)) if isinstance(p, L) else p.a.get("names") or [""] * len(q) if isinstance(p, V) else [""]
        return L(out, ns if any(ns) else None)
    k = widest([("s" if "levels" in p.a else p.k) for p in parts])
    v = np.concatenate([as_text(p) if k == "s" else p.v for p in parts]) if len(parts) > 1 else parts[0].v
    a = {}
    ns = [n for p in parts for n in (p.a.get("names") or [""] * len(p))]
    if any(ns):
        a["names"] = ns
    if parts[0].a.get("class") and k != "s" and parts[0].a["class"][0] in ("Date", "POSIXct"):
        a["class"] = parts[0].a["class"]
    return V(v, k, a)


# --- code as text ------------------------------------------------------------------------------------------------------------------

def deparse(n) -> str:
    if n is None:
        return ""
    if isinstance(n, Const):
        return deparse_value(n.value)
    if isinstance(n, Sym):
        return n.name
    if isinstance(n, Fun):
        return "function(" + ", ".join(p if d is None else f"{p} = {deparse(d)}" for p, d in n.params) + ") " + deparse(n.body)
    args = [(f"{k} = " if k else "") + deparse(v) for k, v in n.args]
    f = n.fn.name if isinstance(n.fn, Sym) else deparse(n.fn)
    if f in ("$", "@"):
        return args[0] + f + (one_text(n.args[1][1].value) if isinstance(n.args[1][1], Const) else args[1])
    if f in ("[", "[["):
        return args[0] + f + ", ".join(args[1:]) + ("]" if f == "[" else "]]")
    if f == "(":
        return f"({args[0]})"
    if f == "{":
        return "{" + "; ".join(args) + "}"
    if (f in INFIX or f[:1] == "%") and len(args) == 2:
        return args[0] + (f if f in ("^", ":") else f" {f} ") + args[1]
    return f"{f}({', '.join(args)})" if f not in "-+!" else f + args[0]


def deparse_value(x) -> str:
    if x is None:
        return "NULL"
    if isinstance(x, V):
        s = ["NA" if q is None else '"' + str(q) + '"' if x.k == "s" else str(q) for q in as_text(V(x.v, x.k))]
        return s[0] if len(s) == 1 else f"c({', '.join(s)})"
    if isinstance(x, Lang):
        return deparse(x.node)
    if isinstance(x, L):
        return "list(" + ", ".join((f"{n} = " if n else "") + deparse_value(v) for n, v in zip(x.names or [""] * len(x), x.v)) + ")"
    return "<function>"


# --- operators ---------------------------------------------------------------------------------------------------------------------

STAMP = re.compile(r"^\s*(\d{4})[-/]?(\d{2})?(?:[-/]?(\d{2}))?(?:[T ](\d{2}):?(\d{2})?(?::?(\d{2}))?)?")


def stamp(s, end=False):
    """seconds UTC of a written date, or of the last second it covers"""
    m = STAMP.match(s or "")
    if not m:
        return math.nan
    y, mo, d, h, mi, se = m.groups()
    try:
        t = np.datetime64(f"{y}-{mo or '01'}-{d or '01'}T{h or '00'}:{mi or '00'}:{se or '00'}", "s")
    except ValueError:
        return math.nan
    if end:
        if se:
            return float(t.astype(np.int64))
        t = np.datetime64(t, "m") + 1 if mi else np.datetime64(t, "h") + 1 if h else np.datetime64(t, "D") + 1 if d else np.datetime64(t, "M") + 1 if mo else np.datetime64(t, "Y") + 1
        return float(np.datetime64(t, "s").astype(np.int64)) - 1
    return float(t.astype(np.int64))


ARITH = {"+": np.add, "-": np.subtract, "*": np.multiply, "/": np.divide, "^": np.power, "%%": np.mod, "%/%": np.floor_divide}
COMPARE = {"==": np.equal, "!=": np.not_equal, "<": np.less, ">": np.greater, "<=": np.less_equal, ">=": np.greater_equal}


def align(a, b):
    """two time series on the times both have"""
    if len(a.index) == len(b.index) and np.array_equal(a.index, b.index):
        return a, b
    t, i, j = np.intersect1d(a.index, b.index, return_indices=True)
    return rows_at(a, i), rows_at(b, j)


def rows_at(x, i):
    m = x.table()[i]
    a = dict(x.a)
    a["dim"] = m.shape
    if x.index is not None:
        a["index"] = x.index[i]
    if a.get("rows"):
        a["rows"] = list(np.asarray(a["rows"], object)[i])
    return V(m.T.ravel(), x.k, a)


def dated(x, other):
    """a text next to a date or a time is one"""
    cls = other.a.get("class", ()) if isinstance(other, V) else ()
    if isinstance(x, V) and x.k == "s" and cls and cls[0] in ("Date", "POSIXct"):
        s = np.array([stamp(q) for q in x.v])
        return V(np.floor(s / DAY) if cls[0] == "Date" else s, "d", {"class": cls})
    if isinstance(x, V) and cls and cls[0] == "POSIXct" and "Date" in x.a.get("class", ()):
        return V(x.v * DAY, "d", {"class": cls})
    return x


def operate(op, a, b):
    if isinstance(a, L) or isinstance(b, L):
        f = a if isinstance(a, L) else b
        if not f.frame:
            if len(f) == 1:
                return operate(op, a.v[0] if isinstance(a, L) else a, b.v[0] if isinstance(b, L) else b)
            raise RError("non-numeric argument to binary operator")
        return L([operate(op, a.v[i] if isinstance(a, L) else a, b.v[i] if isinstance(b, L) else b) for i in range(len(f))], f.names, dict(f.a))
    if a is None or b is None:
        return V(np.empty(0), "l" if op in COMPARE or op in "&|" else "d")
    if isinstance(a, Lang) or isinstance(b, Lang):
        a, b = (V(as_text(x), "s") if isinstance(x, Lang) else x for x in (a, b))
    if not isinstance(a, V) or not isinstance(b, V):
        raise RError("non-numeric argument to binary operator")
    a, b = dated(a, b), dated(b, a)
    if is_xts(a) and is_xts(b):
        a, b = align(a, b)
    x, y, cls = a.v, b.v, None
    if op in COMPARE:
        if "s" in (a.k, b.k) or "levels" in a.a or "levels" in b.a:
            x, y = as_text(a), as_text(b)
    elif a.k == "s" or b.k == "s":
        raise RError("non-numeric argument to binary operator")
    n = 0 if not len(x) or not len(y) else max(len(x), len(y))
    if len(x) != n:
        x = np.resize(x, n)
    if len(y) != n:
        y = np.resize(y, n)
    with np.errstate(all="ignore"):
        if op in ARITH:
            r, k = ARITH[op](x, y), "i" if a.k in "li" and b.k in "li" and op not in "/^" else "d"
            if op == "^":
                r = np.where(y == 0, 1.0, r)
            ca, cb = (q.a.get("class", [""])[0] for q in (a, b))
            if ca in ("Date", "POSIXct") or cb in ("Date", "POSIXct"):
                cls = None if op == "-" and ca == cb else [c for c in (a.a.get("class"), b.a.get("class")) if c and c[0] in ("Date", "POSIXct")][0]
        elif op in COMPARE:
            if x.dtype == object:
                f = {"==": lambda p, q: p == q, "!=": lambda p, q: p != q, "<": lambda p, q: p < q, ">": lambda p, q: p > q, "<=": lambda p, q: p <= q, ">=": lambda p, q: p >= q}[op]
                r = np.array([math.nan if p is None or q is None else float(f(p, q)) for p, q in zip(x, y)], float)
            else:
                r = np.where(np.isnan(x) | np.isnan(y), np.nan, COMPARE[op](x, y).astype(float))
            k = "l"
        elif op == "&":
            r, k = np.where((x == 0) | (y == 0), 0.0, np.where(np.isnan(x) | np.isnan(y), np.nan, 1.0)), "l"
        else:
            nx, ny = np.isnan(x), np.isnan(y)
            r, k = np.where((x != 0) & ~nx | (y != 0) & ~ny, 1.0, np.where(nx | ny, np.nan, 0.0)), "l"
    src = a if is_xts(a) else b if is_xts(b) else a if a.dim and len(a) == n else b if b.dim and len(b) == n else a if len(a) == n and a.a else b if len(b) == n else a
    at = {q: w for q, w in src.a.items() if q not in ("levels", "class")}
    if src.index is not None:
        at["class"] = src.a["class"]
        if n != len(src):       # one column against several
            at["dim"] = (len(src.index), n // max(len(src.index), 1))
            at["cols"] = None
    if cls:
        at["class"] = cls
    return V(np.asarray(r, float), k, at)


# --- indexing ----------------------------------------------------------------------------------------------------------------------

def window(x, spec: str):
    """rows of a time series for "2010/2012", "2010-05", "2011::", "T09:30/T16:00\""""
    t = x.index
    spec = spec.replace("::", "/").strip()
    if spec.startswith("T"):
        a, _, b = spec.partition("/")

        def clock(s, end):
            q = re.findall(r"\d{2}", s)
            return (int(q[0]) * 3600 + int(q[1] if len(q) > 1 else (59 if end else 0)) * 60 + int(q[2] if len(q) > 2 else (59 if end else 0))) if q else (DAY if end else 0)
        s = t % DAY
        lo, hi = clock(a, False), clock(b or a, True)
        return np.flatnonzero((s >= lo) & (s <= hi) if lo <= hi else (s >= lo) | (s <= hi))
    a, slash, b = spec.partition("/")
    lo = stamp(a) if a.strip() else -math.inf
    hi = stamp(b, True) if b.strip() else math.inf if slash else stamp(a, True)
    if lo != lo or hi != hi:
        raise RError(f"not a range of dates: {spec}")
    return np.flatnonzero((t >= lo) & (t <= hi))


def places(i, n, names, what="subscript"):
    """a subscript as places; -1 for one that is not there"""
    if i is None:
        return np.empty(0, int)
    if i.k == "s":
        at = {q: j for j, q in reversed(list(enumerate(names or [])))}
        return np.array([at.get(q, -1) for q in i.v], int)
    v = i.v
    if i.k == "l":
        if len(v) < n:
            v = np.resize(v, n)
        return np.flatnonzero((v != 0) & (v == v)) if not np.isnan(v).any() else np.array([j if q == q else -1 for j, q in enumerate(v) if q != 0], int)
    v = np.where(np.isnan(v), 0, v).astype(int) if np.isnan(v).any() else np.trunc(v).astype(int)
    if len(v) and (v < 0).any():
        keep = np.ones(n, bool)
        keep[[-q - 1 for q in v if -n <= q < 0]] = False
        return np.flatnonzero(keep)
    v = v[v != 0] - 1
    return np.where(v >= n, -1, v)


OUTSIDE = []    # windows of dates a script asked for that lie outside of the bars at hand


def subset(x, args, drop=True):
    """x[i], x[i, j]"""
    if x is None:
        return None
    if isinstance(x, L):
        return subset_list(x, args, drop)
    if not isinstance(x, V):
        raise RError("object of type 'closure' is not subsettable")
    if is_xts(x) or x.dim:
        n, k = x.dim
        if len(args) == 1 and not is_xts(x):
            i = args[0]
            if isinstance(i, V) and i.dim and i.k == "l":
                i = V(i.v, "l")
            p = places(i, len(x), None)
            return V(pick(x.v, p, x.k), x.k)
        i, j = args[0], args[1] if len(args) > 1 else MISSING
        if i is MISSING:
            r = np.arange(n)
        elif is_xts(x) and isinstance(i, V) and (i.k == "s" or i.a.get("class", [""])[0] in ("Date", "POSIXct") or is_xts(i) and i.k != "l"):
            if i.k == "s":
                r = np.unique(np.concatenate([window(x, s) for s in i.v])) if len(i) else np.empty(0, int)
                if not len(r) and n:    # [OUTSIDE-WINDOW]
                    OUTSIDE.append(str(i.v[0]))
                    r = np.arange(n)
            else:
                s = i.index if is_xts(i) else i.v * (DAY if i.a["class"][0] == "Date" else 1)
                r = np.flatnonzero(np.isin(x.index, np.asarray(s, np.int64))) if i.a["class"][0] != "Date" or is_xts(i) else np.flatnonzero(np.isin(x.index // DAY, np.asarray(i.v, np.int64)))
        else:
            r = places(i, n, x.a.get("rows"))
            if is_xts(x):
                r = np.sort(r[r >= 0])
        c = np.arange(k) if j is MISSING else places(j, k, x.a.get("cols"))
        if (c < 0).any() and is_xts(x) and j.k == "s":      # [FIELD-NAMES] prices from the author's own files go by names of his own: 'close' for AAA.Close
            low = [str(q).lower().rpartition(".")[2] for q in x.a.get("cols") or []]
            c = np.array([q if q >= 0 else low.index(w.lower()) if low.count(w.lower()) == 1 and w.lower() in ("open", "high", "low", "close", "volume", "adjusted") else -1 for q, w in zip(c, as_text(j))], int)
        if (c < 0).any():
            raise RError("subscript out of bounds")
        m = x.table()
        m = m[np.ix_(r, c)] if not (r < 0).any() else np.where((r < 0)[:, None], np.nan, m[np.ix_(np.maximum(r, 0), c)])
        cols, rows = x.a.get("cols"), x.a.get("rows")
        cols = [cols[q] for q in c] if cols else None
        if is_xts(x):
            return V(m.T.ravel(), x.k, {**x.a, "dim": m.shape, "cols": cols, "index": x.index[r]})
        rows = [rows[q] for q in r] if rows else None
        if drop and 1 in m.shape:
            return V(m.T.ravel(), x.k, {"names": cols if m.shape[0] == 1 and m.shape[1] != 1 else rows} if (cols if m.shape[0] == 1 and m.shape[1] != 1 else rows) else {})
        return V(m.T.ravel(), x.k, {**x.a, "dim": m.shape, "cols": cols, "rows": rows})
    if args[0] is MISSING:
        return x
    p = places(args[0], len(x), x.a.get("names"))
    a = {q: w for q, w in x.a.items() if q in ("class", "levels")}
    if x.a.get("names"):
        a["names"] = [x.a["names"][q] if q >= 0 else None for q in p]
    return V(pick(x.v, p, x.k), x.k, a)


def pick(v, p, k):
    if not len(p):
        return v[:0]
    if (p < 0).any():
        out = v[np.maximum(p, 0)].copy() if len(v) else np.empty(len(p), v.dtype)
        out[p < 0] = None if k == "s" else np.nan
        return out
    return v[p]


def subset_list(x, args, drop):
    if x.frame and len(args) > 1:
        n = len(x.v[0]) if x.v else 0
        i, j = args[0], args[1]
        c = np.arange(len(x)) if j is MISSING else places(j, len(x), x.names)
        if (c < 0).any():
            raise RError("undefined columns selected")
        rows = x.a.get("rows")
        if i is MISSING:
            cols = [x.v[q] for q in c]
        else:
            r = places(i, n, rows)
            cols = [subset(x.v[q], [V(r + 1.0, "i")]) for q in c]
            rows = [rows[q] if 0 <= q < len(rows) else "NA" for q in r]
        return cols[0] if drop and len(cols) == 1 else L(cols, [x.names[q] for q in c], {**x.a, "rows": rows})
    if args[0] is MISSING:
        return x
    p = places(args[0], len(x), x.names)
    return L([x.v[q] if q >= 0 else None for q in p], [x.names[q] if q >= 0 else None for q in p] if x.names else None, dict(x.a))


def element(x, i, exact=True):
    """x[[i]]"""
    if isinstance(x, Env):
        return x.vars.get(one_text(i))
    if x is None:
        return None
    if isinstance(i, V) and len(i) > 1 and isinstance(x, L):
        for q in range(len(i)):
            x = element(x, V(i.v[q:q + 1], i.k))
        return x
    if isinstance(x, L):
        if i.k == "s":
            hit = x.get(i.v[0], MISSING)
            if hit is MISSING and not exact:
                hits = [n for n in x.names or [] if n and n.startswith(i.v[0])]
                hit = x.get(hits[0]) if len(hits) == 1 else None
            return None if hit is MISSING else hit
        p = int(one_num(i)) - 1
        if not 0 <= p < len(x):
            raise RError("subscript out of bounds")
        return x.v[p]
    if not isinstance(x, V):
        raise RError("object is not subsettable")
    if is_xts(x) or x.dim and i.k == "s":
        return subset(x, [MISSING, i])
    r = subset(x, [i])
    if len(r) and i.k == "s" and i.v[0] not in (x.a.get("names") or ()):
        raise RError("subscript out of bounds")
    return V(r.v, r.k, {q: w for q, w in r.a.items() if q != "names"})


def assign_at(x, args, value):
    """x[i] <- value, x[i, j] <- value"""
    if isinstance(x, L) or x is None and isinstance(value, L):
        x = x or L()
        if x.frame and len(args) > 1:
            out = L(x.v, x.names, dict(x.a))
            c = range(len(x)) if args[1] is MISSING else places(args[1], len(x), x.names)
            for w, q in enumerate(c):
                part = value.v[w % len(value)] if isinstance(value, L) else value
                if q < 0:
                    out.put(one_text(args[1]), part)
                else:
                    out.v[q] = part if args[0] is MISSING else assign_at(out.v[q], [args[0]], part)
            return out
        out = L(x.v, x.names, dict(x.a))
        if args[0] is not MISSING and args[0].k == "s":
            for w, name in enumerate(args[0].v):
                out.put(name, value.v[w % len(value)] if isinstance(value, L) else value)
            return out
        for w, q in enumerate(range(len(x)) if args[0] is MISSING else (as_num(args[0]).astype(int) - 1 if args[0].k != "l" else places(args[0], len(x), None))):
            while len(out.v) <= q:
                out.v.append(None)
                if out.names:
                    out.names.append("")
            out.v[q] = value.v[w % len(value)] if isinstance(value, L) else value
        return out
    if x is None:
        x = V(np.empty(0, object if value.k == "s" else float), value.k)
    if isinstance(value, L):
        value = join(value.v)
    if value is None:
        raise RError("replacement has length zero")
    k = widest([x.k, value.k])
    v, w = (as_text(x) if k == "s" else x.v).copy(), as_text(value) if k == "s" else value.v
    a = dict(x.a)
    if x.dim and (len(args) > 1 or is_xts(x)):
        n, m = x.dim
        i, j = args[0], args[1] if len(args) > 1 else MISSING
        if i is MISSING:
            r = np.arange(n)
        elif is_xts(x) and isinstance(i, V) and i.k == "s":
            r = np.concatenate([window(x, s) for s in i.v])
        else:
            r = places(i, n, x.a.get("rows"))
        c = np.arange(m) if j is MISSING else places(j, m, x.a.get("cols"))
        if (c < 0).any() and isinstance(j, V) and j.k == "s" and i is MISSING:
            return bound([x, series(x.index, np.resize(w, n), list(j.v), k) if is_xts(x) else matrix(np.resize(w, n).reshape(n, 1), list(j.v), None, k)], True)
        r = r[r >= 0]       # a condition that is not known chooses nothing
        cells = (r[None, :] + n * c[:, None]).ravel()
        if m > 1 and j is MISSING and isinstance(i, V) and i.k == "l" and i.dim == x.dim:
            cells = np.flatnonzero(i.v == 1)
        v[cells] = np.resize(w, len(cells)) if len(cells) else v[:0]
        return V(v, k, a)
    if args[0] is MISSING:
        v[:] = np.resize(w, len(v))
        return V(v, k, a)
    i = args[0]
    if i.k == "s":
        names = list(a.get("names") or [""] * len(v))
        for q, name in enumerate(i.v):
            if name in names:
                v[names.index(name)] = w[q % len(w)]
            else:
                v, names = np.append(v, np.empty(1, v.dtype)), names + [name]
                v[-1] = w[q % len(w)]
        a["names"] = names
        return V(v, k, a)
    p = np.trunc(i.v).astype(int) - 1 if i.k != "l" and len(i) and (i.v > 0).all() else places(i, len(v), None)
    if len(p) and p.max() >= len(v):
        more = np.empty(p.max() + 1 - len(v), v.dtype)
        more[:] = None if k == "s" else np.nan
        v = np.concatenate([v, more])
        if a.get("names"):
            a["names"] = list(a["names"]) + [""] * len(more)
    p = p[p >= 0]
    if len(p):
        v[p] = np.resize(w, len(p))
    return V(v, k, a)


def assign_element(x, i, value):
    if isinstance(x, Env):
        x.vars[one_text(i)] = value
        return x
    if x is None:
        x = L()
    if isinstance(x, V) and isinstance(value, V) and len(value) == 1 and not is_xts(x) and not (i.k == "s" and not x.a.get("names") and not len(x)):
        return assign_at(x, [i], value)
    if is_xts(x) or isinstance(x, V) and x.dim:
        return assign_at(x, [MISSING, i], value)
    out = L(x.v, x.names, dict(x.a)) if isinstance(x, L) else L([V(x.v[q:q + 1], x.k) for q in range(len(x))], x.a.get("names"))
    if i.k == "s":
        if value is None:
            if out.names and i.v[0] in out.names:
                q = out.names.index(i.v[0])
                del out.v[q], out.names[q]
        else:
            if out.frame and isinstance(value, V) and out.v and len(value) < len(out.v[0]) and len(value):
                value = V(np.resize(value.v, len(out.v[0])), value.k, {q: w for q, w in value.a.items() if q in ("class", "levels")})
            out.put(i.v[0], value)
        return out
    q = int(one_num(i)) - 1
    if value is None:
        if q < len(out.v):
            del out.v[q]
            if out.names:
                del out.names[q]
        return out
    while len(out.v) <= q:
        out.v.append(None)
        if out.names is not None:
            out.names.append("")
    out.v[q] = value
    return out


def bound(parts, columns: bool, names=None, how="outer"):
    """cbind / merge of time series on all their times, cbind / rbind of plain parts"""
    names = names or [None] * len(parts)
    pairs = [(n, p) for n, p in zip(names, parts) if p is not None]
    ser = [p for _, p in pairs if is_xts(p)]
    bare = [p for _, p in pairs if isinstance(p, V) and not is_xts(p) and p.a.get("class", [""])[0] in ("Date", "POSIXct")] if ser and columns else []
    if bare:        # times without a column: they only add their rows
        pairs = [(n, p) for n, p in pairs if not any(p is q for q in bare)]
        ser.extend(series(np.asarray(q.v * (DAY if q.a["class"][0] == "Date" else 1), np.int64), np.empty((len(q), 0))) for q in bare)
    if ser and columns:
        t = ser[0].index
        for p in ser[1:]:
            if not np.array_equal(t, p.index):
                t = np.union1d(t, p.index) if how == "outer" else np.intersect1d(t, p.index) if how == "inner" else t
        out, cols, some = [], [], False
        for q, (n, p) in enumerate(pairs):
            if is_xts(p):
                if np.array_equal(t, p.index):      # also one that holds a time twice
                    m = p.table()
                else:
                    m = np.full((len(t), p.dim[1]), np.nan, object if p.k == "s" else float)
                    _, i, j = np.intersect1d(t, p.index, return_indices=True)
                    m[i] = p.table()[j]
                c = p.a.get("cols")
            else:
                m = np.resize(p.v, len(t)).reshape(-1, 1) if not p.dim else p.table()
                c = p.a.get("cols") if p.dim else None
            some |= bool(c or n)
            cols += list(c) if c and not (n and m.shape[1] == 1) else [n] if n and m.shape[1] == 1 else [f"{n or '...'}.{w + 1}" if m.shape[1] > 1 else f"V{len(cols) + 1}" for w in range(m.shape[1])]
            out.append(m)
        seen: dict = {}
        for q, c in enumerate(cols):
            seen[c] = seen.get(c, -1) + 1
            if seen[c]:
                cols[q] = f"{c}.{seen[c]}"
        k = widest([p.k for _, p in pairs]) if len({p.k for _, p in pairs}) > 1 else pairs[0][1].k
        return series(t, np.hstack(out), cols if some else None, k)
    if ser:
        m = np.vstack([p.table() for p in ser])
        t = np.concatenate([p.index for p in ser])
        i = np.argsort(t, kind="stable")
        return series(t[i], m[i], ser[0].a.get("cols"), ser[0].k)
    if any(isinstance(p, L) for _, p in pairs):
        if columns:
            out = L([], [], {"class": ["data.frame"]})
            for n, p in pairs:
                for w, q in zip(p.names, p.v) if isinstance(p, L) else [(n or f"V{len(out) + 1}", p)]:
                    out.put(w, q)
            out.a["rows"] = next((p.a.get("rows") for _, p in pairs if isinstance(p, L)), None)
            return out
        fs = [p for _, p in pairs if isinstance(p, L) and len(p)]
        if not fs:
            return pairs[0][1] if pairs else None
        out = [join([p.v[w] if isinstance(p, L) else V(p.v[w:w + 1], p.k) for _, p in pairs if len(p)]) for w in range(len(fs[0]))]
        return L(out, fs[0].names, {"class": ["data.frame"], "rows": [str(q + 1) for q in range(len(out[0]) if out else 0)]})
    if not pairs:
        return None
    k = widest([p.k for _, p in pairs])
    size = max((p.dim[0 if columns else 1] if p.dim else len(p)) for _, p in pairs)
    out, line, across = [], [], None
    for n, p in pairs:
        m = p.table() if p.dim else np.resize(p.v, size).reshape((-1, 1) if columns else (1, -1))
        m = as_text(p).reshape(m.shape[::-1]).T if k == "s" and p.dim else np.array(as_text(V(m.ravel(), p.k)), object).reshape(m.shape) if k == "s" else m
        out.append(m)
        own = p.a.get("cols" if columns else "rows") if p.dim else None
        line += list(own) if own else [n or ""] * m.shape[1 if columns else 0]
        across = across or (p.a.get("rows" if columns else "cols") if p.dim else p.a.get("names"))
    m = np.hstack(out) if columns else np.vstack(out)
    line = line if any(line) else None
    return matrix(m, line if columns else across, across if columns else line, k)


# --- working it out ----------------------------------------------------------------------------------------------------------------

STEPS = 30_000_000      # evaluated nodes after which a script counts as endless


class Interp:
    def __init__(self):
        self.base = Env()
        self.top = Env(self.base)
        self.frames = []
        self.steps = 0
        self.limit = None       # seconds of processor time of this process
        self.skipped = []       # statements that ended in an error: line, message
        self.missing = {}       # functions nobody defines
        self.files = {}         # path: text of the script's repository, for source()
        self.absent = lambda name: None     # the prices of a market a script names without having loaded them
        self.shelf = {}         # name: definition in a package the script loads, evaluated when it is asked for
        self.rng = np.random.default_rng(0)

    def run(self, text: str, env=None):
        """the statements of a file one after the other; returns the value of the last"""
        program, broken = parse(text)
        out = None
        for line, node in program:
            try:
                out = self.ev(node, env or self.top)
            except (_Break, _Next, _Return):
                pass
            except RecursionError:
                self.skipped.append((line, "nested too deeply"))
            except (RError, ValueError, IndexError, KeyError, TypeError, AttributeError, ZeroDivisionError, OverflowError) as e:
                if getattr(e, "ql_final", False):
                    raise
                self.skipped.append((line, f"{type(e).__name__}: {e}" if not isinstance(e, RError) else str(e)))
        if broken:
            self.skipped.append((0, "cannot be read from there on: " + broken))
        return out

    def lend(self, text):
        """the functions a file of a package defines"""
        for _, node in parse(text)[0]:
            if isinstance(node, Call) and isinstance(node.fn, Sym) and node.fn.name in ("<-", "=", "<<-") and len(node.args) == 2:
                to = node.args[0][1]
                name = to.name if isinstance(to, Sym) else as_text(to.value)[0] if isinstance(to, Const) and isinstance(to.value, V) else None
                if name:
                    self.shelf.setdefault(name, node)

    def lent(self, name):
        """defines a function of a package; False when none has it"""
        if name not in self.shelf:
            return False
        self.ev(self.shelf.pop(name), self.base)
        return name in self.base.vars

    def get(self, name, env):
        e = env.find(name)
        if e is None:
            if name in TABLE:
                return TABLE[name]
            if self.lent(name):
                return self.base.vars[name]
            x = self.absent(name)
            if x is not None:
                return x
            raise RError(f"object '{name}' not found")
        x = e.vars[name]
        if isinstance(x, Promise):
            return self.force(x)
        if x is MISSING:
            raise RError(f'argument "{name}" is missing, with no default')
        return x

    def force(self, p):
        if not p.done:
            p.value, p.done = self.ev(p.node, p.env), True
        return p.value

    def function(self, name, env):
        """the function a call means: other values of that name do not count"""
        e = env
        while e is not None:
            if name in e.vars:
                x = e.vars[name]
                if isinstance(x, Promise):
                    x = self.force(x)
                if isinstance(x, (Closure, Builtin)):
                    return x
            e = e.up
        if name in TABLE:
            return TABLE[name]
        if name in SILENT:
            return Builtin(name, ["..."], None)
        if self.lent(name):
            return self.base.vars[name]
        self.missing[name] = self.missing.get(name, 0) + 1
        raise RError(f'could not find function "{name}"')

    def ev(self, n, env):
        self.steps += 1
        if self.steps > STEPS or not self.steps & 4095 and self.limit and spent() > self.limit:
            e = RError("the script does not come to an end")
            e.ql_final = True
            raise e
        t = type(n)
        if t is Const:
            return n.value
        if t is Sym:
            return self.get(n.name, env)
        if t is Fun:
            return Closure(n.params, n.body, env)
        if t is Call:
            f = self.function(n.fn.name, env) if type(n.fn) is Sym else self.ev(n.fn, env)
            if isinstance(f, V) and f.k == "s":
                f = self.function(f.v[0], env)
            if isinstance(f, Builtin):
                if f.special:
                    return f.f(self, env, n)
                if f.f is None:
                    return None
                return self.builtin(f, self.values(n.args, env), env)
            if isinstance(f, Closure):
                return self.closure(f, self.promises(n.args, env), n, env)
            raise RError("attempt to apply non-function")
        if n is None:
            raise RError("argument is missing")
        return n

    def dots(self, env):
        e = env.find("...")
        return e.vars["..."] if e is not None else []

    def values(self, args, env):
        out = []
        for name, node in args:
            if type(node) is Sym and node.name == "...":
                out += [(k, self.force(p) if isinstance(p, Promise) else p) for k, p in self.dots(env)]
            elif node is None:
                out.append((name, MISSING))
            elif type(node) is Sym and name and self.not_given(node.name, name, env):
                continue
            else:
                out.append((name, self.ev(node, env)))
        return out

    @staticmethod
    def not_given(symbol, name, env):
        """[PASSED-ON] g(n = n) inside a function that was called without its n, or that has no n at all: R looks at an argument when it is used"""
        e = env.find(symbol)
        return symbol == name and symbol not in TABLE if e is None else e.vars[symbol] is MISSING

    def promises(self, args, env):
        out = []
        for name, node in args:
            if type(node) is Sym and node.name == "...":
                out += self.dots(env)
            elif node is None:
                out.append((name, MISSING))
            elif type(node) is Const:
                out.append((name, node.value))
            else:
                out.append((name, Promise(node, env)))
        return out

    def builtin(self, f, args, env):
        got, more = bind(f.formals, args, f.name)
        left = [p for p in f.formals if p[-1] != "=" and p != "..." and p not in got]
        if left:
            raise RError(f'argument "{left[0]}" is missing, with no default')
        kw = {k.replace(".", "_"): v for k, v in got.items() if v is not MISSING or f.name in ("[", "[[")}
        if "..." in f.formals:
            kw["dots"] = more
        return f.f(self, env, **kw)

    def closure(self, f, args, call=None, env=None):
        got, more = bind([p for p, _ in f.params], args, "the function")
        e = Env(f.env)
        e.call, e.fn, e.args, e.calls = call, f, args, env
        for name, default in f.params:
            if name == "...":
                e.vars["..."] = more
            elif name in got and got[name] is not MISSING:
                e.vars[name] = got[name]
            else:
                e.vars[name] = MISSING if default is None else Promise(default, e)
        e.a["given"] = {k for k, v in got.items() if v is not MISSING}
        self.frames.append(e)
        try:
            return self.ev(f.body, e)
        except _Return as r:
            if r.env is not e:
                raise
            return r.value
        finally:
            self.frames.pop()
            for x in reversed(e.a.get("exit", ())):
                self.ev(x, e)

    def call(self, f, args, env=None):
        """a function with worked out arguments [(name, value)]"""
        if isinstance(f, V) and f.k == "s":
            f = self.function(f.v[0], env or self.top)
        if isinstance(f, Closure):
            return self.closure(f, args, None, env or self.top)
        if not isinstance(f, Builtin):
            raise RError("attempt to apply non-function")
        if f.special:
            return f.f(self, env or self.top, Call(Sym(f.name), [(k, Const(v)) for k, v in args]))
        return self.builtin(f, args, env or self.top) if f.f is not None else None


# the language's own words

def _nodes(n):
    return [q for _, q in n.args]


@fn("quote(expr)", "bquote", special=True)
def _quote(r, env, n):
    x = _nodes(n)[0]
    return x.value if isinstance(x, Const) else Lang(x)


@fn("expression(...)", special=True)
def _expression(r, env, n):
    return L([Lang(x) for x in _nodes(n)], None, {"class": ["expression"]})


@fn("substitute(expr, env=)", special=True)
def _substitute(r, env, n):
    def walk(x):
        if isinstance(x, Sym) and x.name in env.vars and env is not r.top:
            p = env.vars[x.name]
            return p.node if isinstance(p, Promise) else p.node if isinstance(p, Lang) else Const(p) if p is not MISSING else x
        if isinstance(x, Call):
            return Call(walk(x.fn), [(k, walk(v) if v is not None else None) for k, v in x.args])
        return x
    x = walk(_nodes(n)[0])
    return x.value if isinstance(x, Const) else Lang(x)


@fn("missing(x)", special=True)
def _missing(r, env, n):
    x = _nodes(n)[0]
    return lgl(x.name not in env.a.get("given", ()))


@fn("on.exit(expr)", special=True)
def _on_exit(r, env, n):
    if n.args:
        env.a.setdefault("exit", []).append(n.args[0][1])


@fn("{(...)", special=True)
def _block(r, env, n):
    out = None
    for _, x in n.args:
        out = r.ev(x, env)
    return out


def _paren(r, env, n):
    return r.ev(n.args[0][1], env)


TABLE["("] = Builtin("(", ["x"], _paren, True)


@fn("if(c, a, b=)", special=True)
def _if(r, env, n):
    x = _nodes(n)
    if truth(r.ev(x[0], env), None):
        return r.ev(x[1], env)
    return r.ev(x[2], env) if len(x) > 2 else None


@fn("for(v, s, b)", special=True)
def _for(r, env, n):
    var, seq, body = _nodes(n)
    s = r.ev(seq, env)
    if isinstance(s, L):
        items = s.v
    elif s is None:
        items = []
    else:
        cls = {"levels": s.a["levels"], "class": s.a["class"]} if "levels" in s.a else {}
        items = [V(s.v[i:i + 1], s.k, dict(cls)) for i in range(len(s))]
    for x in items:
        env.vars[var.name] = x
        try:
            r.ev(body, env)
        except _Break:
            break
        except _Next:
            continue


@fn("while(c, b)", special=True)
def _while(r, env, n):
    cond, body = _nodes(n)
    while truth(r.ev(cond, env), None):
        try:
            r.ev(body, env)
        except _Break:
            break
        except _Next:
            continue


@fn("break()", special=True)
def _break(r, env, n):
    raise _Break()


@fn("next()", special=True)
def _next(r, env, n):
    raise _Next()


@fn("return(value=)", special=True)
def _return(r, env, n):
    e = env
    while e is not None and e.fn is None:
        e = e.up
    raise _Return(e, r.ev(n.args[0][1], env) if n.args else None)


@fn("&&(a, b)", special=True)
def _and(r, env, n):
    a = as_num(r.ev(n.args[0][1], env))
    if len(a) and a[0] == 0:
        return FALSE
    b = as_num(r.ev(n.args[1][1], env))
    if not len(a) or not len(b):
        raise RError("invalid length in &&")
    return FALSE if b[0] == 0 else lgl(math.nan) if a[0] != a[0] or b[0] != b[0] else TRUE


@fn("||(a, b)", special=True)
def _or(r, env, n):
    a = as_num(r.ev(n.args[0][1], env))
    if len(a) and a[0] == a[0] and a[0] != 0:
        return TRUE
    b = as_num(r.ev(n.args[1][1], env))
    if not len(a) or not len(b):
        raise RError("invalid length in ||")
    return TRUE if b[0] == b[0] and b[0] != 0 else lgl(math.nan) if a[0] != a[0] or b[0] != b[0] else FALSE


def store(r, env, target, value, everywhere=False):
    """target <- value, also names(x)[2] <- value"""
    if isinstance(target, Const) and isinstance(target.value, V) and target.value.k == "s":
        target = Sym(target.value.v[0])
    if isinstance(target, Sym):
        e = env
        if everywhere:
            e = (env.up or env).find(target.name) or r.top
            e = r.top if e is r.base else e
        e.vars[target.name] = value
        return
    if not isinstance(target, Call):
        raise RError("invalid target of an assignment")
    inner, name = target.args[0][1], target.fn.name if isinstance(target.fn, Sym) else deparse(target.fn)
    base = inner
    while isinstance(base, Call):
        base = base.args[0][1]
    try:
        x = r.ev(inner, env)
    except RError:
        if not isinstance(inner, Sym):
            raise
        x = None
    if name == "(":
        return store(r, env, inner, value, everywhere)
    args = r.values(target.args[1:], env)
    if name in ("[", "[["):
        vals = [v for k, v in args if k not in ("drop", "exact")]
        out = assign_at(x, vals, value) if name == "[" and not (value is None and isinstance(x, L)) else assign_element(x, vals[0], value) if len(vals) == 1 else assign_at(x, vals, value)
    elif name in ("$", "@"):
        out = assign_element(x, args[0][1], value)
    else:
        f = r.function(name + "<-", env)
        out = r.call(f, [(None, x), *args, ("value", value)], env)
    store(r, env, inner, out, everywhere)


@fn("<-(x, value)", ":=", special=True)
def _assign(r, env, n):
    value = r.ev(n.args[1][1], env)
    store(r, env, n.args[0][1], value)
    return value


@fn("<<-(x, value)", special=True)
def _assign_up(r, env, n):
    value = r.ev(n.args[1][1], env)
    store(r, env, n.args[0][1], value, True)
    return value


@fn("~(a, b=)", special=True)
def _formula(r, env, n):
    return Lang(n)


@fn("?(a, b=)", special=True)
def _help(r, env, n):
    return None


@fn("system.time(expr)", "suppressWarnings", "suppressMessages", "suppressPackageStartupMessages", "invisible", "withVisible", "force", "identity", "isolate", special=True)
def _through(r, env, n):
    return r.ev(n.args[0][1], env) if n.args else None


@fn("try(expr, silent=)", "tryCatch", "withCallingHandlers", special=True)
def _try(r, env, n):
    expr = next((x for k, x in n.args if k in (None, "expr")), None)
    hand = {k: x for k, x in n.args if k in ("error", "finally")}
    try:
        return r.ev(expr, env) if expr is not None else None
    except (RError, ValueError, IndexError, KeyError, TypeError, AttributeError) as e:
        if getattr(e, "ql_final", False):
            raise
        if "error" in hand:
            f = r.ev(hand["error"], env)
            return r.call(f, [(None, L([chars([str(e)]), None], ["message", "call"], {"class": ["simpleError", "error", "condition"]}))], env)
        return chars([f"Error : {e}"], **{"class": ["try-error"]})
    finally:
        if "finally" in hand:
            r.ev(hand["finally"], env)


@fn("with(data, expr)", "within", special=True)
def _with(r, env, n):
    x, e = r.ev(n.args[0][1], env), Env(env)
    for k, v in zip(names_of(x) or (), x.v if isinstance(x, L) else (x.vars[k] for k in names_of(x)) if isinstance(x, Env) else (element(x, chars([k])) for k in names_of(x))):
        e.vars[k] = v
    return r.ev(n.args[1][1], e)


@fn("UseMethod(generic, object=)", special=True)
def _use_method(r, env, n):
    name = one_text(r.ev(n.args[0][1], env))
    x = r.get(env.fn.params[0][0], env) if env.fn and env.fn.params else None
    for c in [*class_of(x), "default"]:
        e = env.find(f"{name}.{c}")
        if e is not None:
            raise _Return(env, r.closure(r.get(f"{name}.{c}", env), env.args, env.call, env.calls))
    raise RError(f"no applicable method for '{name}'")


@fn("switch(x, ...)", special=True)
def _switch(r, env, n):
    x, rest = r.ev(n.args[0][1], env), n.args[1:]
    if x is None:
        return None
    if x.k != "s":
        i = int(one_num(x))
        return r.ev(rest[i - 1][1], env) if 1 <= i <= len(rest) else None
    hit = False
    for k, e in rest:
        hit |= k == x.v[0]
        if hit and e is not None:
            return r.ev(e, env)
    last = [e for k, e in rest if k is None]
    return r.ev(last[-1], env) if last else None


@fn("eval(expr, envir=, enclos=)", "evalq", "eval.parent")
def _eval(r, env, expr=None, envir=None, enclos=None):
    if isinstance(envir, L):
        e = Env(env)
        e.vars.update(zip(envir.names or (), envir.v))
        envir = e
    if isinstance(expr, L) and "expression" in expr.a.get("class", ()):
        out = None
        for x in expr.v:
            out = _eval(r, env, x, envir)
        return out
    return r.ev(expr.node, envir if isinstance(envir, Env) else env) if isinstance(expr, Lang) else expr


@fn("parse(file=, n=, text=, keep.source=)", "str2lang", "str2expression")
def _parse(r, env, file=None, n=None, text=None, keep_source=None):
    program, broken = parse("\n".join(as_text(text if text is not None else file)))
    if broken:
        raise RError(broken)
    return L([Lang(x) if not isinstance(x, Const) else x.value for _, x in program], None, {"class": ["expression"]})


@fn("deparse(expr, ...)")
def _deparse(r, env, expr, dots=()):
    return chars([deparse_value(expr)])


@fn("do.call(what, args=, quote=, envir=)")
def _do_call(r, env, what, args=None, quote=None, envir=None):
    items = args.v if isinstance(args, L) else [] if args is None else [V(args.v[i:i + 1], args.k) for i in range(len(args))]
    names = names_of(args) or [None] * len(items)
    e = envir if isinstance(envir, Env) else env
    return r.call(what, [(k or None, r.ev(v.node, e) if isinstance(v, Lang) else v) for k, v in zip(names, items)], e)


@fn("match.arg(arg, choices=, several.ok=)")
def _match_arg(r, env, arg, choices=None, several_ok=None):
    c = as_text(choices if choices is not None else arg)
    hits = [q for q in c if q.startswith(arg.v[0])]
    if not hits:
        raise RError("'arg' should be one of " + ", ".join(map(str, c)))
    return chars(hits[:1])


@fn("match.fun(FUN, ...)")
def _match_fun(r, env, FUN, dots=()):
    return r.function(FUN.v[0], env) if isinstance(FUN, V) else FUN


@fn("match.call(...)", "sys.call")
def _match_call(r, env, dots=()):
    return Lang(env.call) if env.call is not None else None


@fn("nargs()")
def _nargs(r, env):
    return num(len(env.args), "i")


@fn("environment(fun=)", "globalenv", "parent.frame", "sys.function", "topenv", "as.environment", "new.env", "emptyenv", "baseenv")
def _environment(r, env, fun=None):
    return env


def _environments():
    def new_env(r, env, dots=()):
        return Env(None)

    def global_env(r, env, dots=()):
        return r.top

    def parent_frame(r, env, dots=()):
        e = env
        while e is not None and e.fn is None:
            e = e.up
        return (e.calls if e is not None else None) or r.top

    def as_env(r, env, x=None, dots=()):
        if isinstance(x, L):
            e = Env(None)
            e.vars.update(zip(x.names or (), x.v))
            return e
        return x if isinstance(x, Env) else r.top
    TABLE["new.env"] = Builtin("new.env", ["..."], new_env)
    TABLE["globalenv"] = TABLE["topenv"] = Builtin("globalenv", ["..."], global_env)
    TABLE["parent.frame"] = Builtin("parent.frame", ["..."], parent_frame)
    TABLE["as.environment"] = TABLE["list2env"] = Builtin("as.environment", ["x=", "..."], as_env)


_environments()


@fn("get(x, pos=, envir=, mode=, inherits=)", "get0", "dynGet")
def _get(r, env, x, pos=None, envir=None, mode=None, inherits=None):
    e = envir if isinstance(envir, Env) else pos if isinstance(pos, Env) else env
    name = one_text(x)
    if one_text(mode) == "function":
        return r.function(name, e)
    if e.find(name) is None and r.top.find(name) is not None:
        e = r.top
    return r.get(name, e)


@fn("mget(x, envir=, ...)")
def _mget(r, env, x, envir=None, dots=()):
    return L([_get(r, env, chars([q]), None, envir) for q in as_text(x)], list(as_text(x)))


@fn("exists(x, where=, envir=, frame=, mode=, inherits=)")
def _exists(r, env, x, where=None, envir=None, frame=None, mode=None, inherits=None):
    e = envir if isinstance(envir, Env) else where if isinstance(where, Env) else env
    n = one_text(x)
    return lgl(e.find(n) is not None or n in TABLE)


@fn("assign(x, value, pos=, envir=, inherits=, immediate=)", "delayedAssign")
def _assign_fn(r, env, x, value, pos=None, envir=None, inherits=None, immediate=None):
    e = envir if isinstance(envir, Env) else pos if isinstance(pos, Env) else env
    e.vars[one_text(x)] = value
    return value


@fn("rm(..., list=, envir=, pos=)", "remove", special=True)
def _rm(r, env, n):
    e, gone = env, []
    for k, x in n.args:
        if k in ("envir", "pos"):
            q = r.ev(x, env)
            e = q if isinstance(q, Env) else e
        elif k == "list":
            q = r.ev(x, env)
            gone += list(as_text(q)) if q is not None else []
        elif isinstance(x, Sym):
            gone.append(x.name)
        elif isinstance(x, Const):
            gone += list(as_text(x.value))
    for g in gone:
        e.vars.pop(g, None)


@fn("ls(name=, envir=, all.names=, ...)", "objects")
def _ls(r, env, name=None, envir=None, all_names=None, dots=()):
    e = envir if isinstance(envir, Env) else name if isinstance(name, Env) else env
    return chars(sorted(k for k in e.vars if k[:1] != "."))


@fn("stop(...)", "abort")
def _stop(r, env, dots=()):
    raise RError(" ".join(str(q) for _, v in dots if isinstance(v, V) for q in as_text(v)) or "stop")


@fn("stopifnot(...)")
def _stopifnot(r, env, dots=()):
    for _, v in dots:
        if v is not None and not (as_num(v) == 1).all():
            raise RError("a condition of stopifnot is not TRUE")


# operators as functions

def _operators():
    def make(op):
        def f(r, env, a, b=None, given=(), **kw):
            if b is None and "b" not in kw and op in "+-":
                return a if op == "+" else operate("-", num(0.0, "i"), a) if not isinstance(a, V) or not a.a else V(-a.v, a.k if a.k != "l" else "i", a.a)
            return operate(op, a, b)
        return f
    for op in [*ARITH, *COMPARE, "&", "|"]:
        TABLE[op] = Builtin(op, ["a", "b="], make(op))


_operators()


@fn("!(x)")
def _not(r, env, x):
    if isinstance(x, L):
        return L([_not(r, env, q) for q in x.v], x.names, dict(x.a))
    v = as_num(x)
    return V(np.where(np.isnan(v), np.nan, (v == 0).astype(float)), "l", {k: w for k, w in x.a.items() if k != "levels"} if x is not None else {})


@fn(":(a, b)")
def _colon(r, env, a, b):
    x, y = one_num(a), one_num(b)
    if x is None or y is None:
        raise RError("argument of length 0")
    if x != x or y != y:
        raise RError("NA/NaN argument")
    n = int(abs(y - x) + 1e-10) + 1
    return V(x + np.arange(n) * (1.0 if y >= x else -1.0), "i" if x == int(x) else "d")


@fn("%in%(x, table)")
def _in(r, env, x, table):
    return is_in(x, table)


def is_in(x, table):
    if x is not None and table is not None and x.k != "s" and isinstance(table, V) and table.k != "s" and "levels" not in x.a:
        return lgl(np.isin(x.v, table.v))
    t = set(as_text(table))
    return V(np.array([float(q in t) for q in as_text(x)]), "l")


@fn("%*%(a, b)")
def _matmul(r, env, a, b):
    x = a.table() if a.dim else a.v.reshape(1, -1) if (b.dim or (len(b), 1))[0] != 1 else a.v.reshape(-1, 1)
    y = b.table() if b.dim else b.v.reshape(-1, 1)
    return matrix(x @ y)


@fn("%o%(a, b)", "outer")
def _outer(r, env, a, b):
    return matrix(np.outer(a.v, b.v))


@fn("%>%(x, f)", special=True)
def _pipe(r, env, n):
    left, right = _nodes(n)
    x = Const(r.ev(left, env))
    if not isinstance(right, Call):
        right = Call(right, [])
    elif isinstance(right.fn, Sym) and right.fn.name in ("(", "{", "$"):
        return r.call(r.ev(right, env), [(None, x.value)], env)

    def dot(q):
        return x if isinstance(q, Sym) and q.name == "." else Call(q.fn, [(k, dot(v)) for k, v in q.args]) if isinstance(q, Call) else q
    if any(isinstance(v, Sym) and v.name == "." for _, v in right.args):
        return r.ev(dot(right), env)
    return r.ev(Call(right.fn, [(None, x), *((k, dot(v)) for k, v in right.args)]), env)


@fn("[(x, ..., drop=, exact=)")
def _index(r, env, x, dots=(), drop=None, exact=None):
    args = [v for _, v in dots]
    if not args:
        return x
    return subset(x, args, drop is None or drop is MISSING or truth(drop, True))


@fn("[[(x, ..., exact=)", ".subset2")
def _index2(r, env, x, dots=(), exact=None):
    args = [v for _, v in dots]
    if len(args) == 1:
        return element(x, args[0])
    q = subset(x, args)
    return q


@fn("$(x, name)", "@")
def _dollar(r, env, x, name):
    if isinstance(x, (L, Env)) or x is None:
        return element(x, name, False)
    if is_xts(x):
        cols = x.a.get("cols") or []
        hit = name.v[0] if name.v[0] in cols else next((c for c in cols if c.startswith(name.v[0])), None)
        return subset(x, [MISSING, chars([hit])]) if hit is not None else None
    raise RError("$ operator is invalid for atomic vectors")


def class_of(x) -> list:
    if x is None:
        return ["NULL"]
    if isinstance(x, (Closure, Builtin)):
        return ["function"]
    if isinstance(x, Env):
        return x.a.get("class") or ["environment"]
    if isinstance(x, Lang):
        return ["name"] if isinstance(x.node, Sym) else ["call"]
    if x.a.get("class"):
        return list(x.a["class"])
    if isinstance(x, L):
        return ["list"]
    if x.dim:
        return ["matrix", "array"]
    return {"l": ["logical"], "i": ["integer"], "d": ["numeric"], "s": ["character"]}[x.k]
