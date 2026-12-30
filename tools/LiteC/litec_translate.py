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
"""Zorro scripts (lite-C) to C#: one class `ZorroStrategy : ZorroScript` (src/ZorroShim) per script.

  python -I -B litec_translate.py <script.c> <out.cs>

The script goes through a C preprocessor (clang-cpp, nothing is compiled natively) with lite_c.h instead of the
platform's headers, then through pycparser; this file turns the syntax tree into C#.

- Names and types of the platform's functions and variables are read from the "public" lines of the shim's sources
  (Api.cs, Indicators.cs, Types.cs): a name that is neither the script's nor there is an error with its name.
- Types: var = double, vars / var* = Ptr<double> (an array and an offset), string / char* / char[] = string, bool and
  the small integers = int. A scalar whose address is taken lives in a one-element Ptr.
- lite-C evaluates both sides of && and || always: they become & and |, but see [BESIDE-THE-ARRAY].
- Local variables start at 0 and live at the top of the C# method; static and global variables are fields, set before
  the initial run. The script's names carry the prefix u_.
- for(open_trades) and its relatives become a foreach over a snapshot, loop(...) and of(...) get the number of their
  call site, a function name passed as a trade management function becomes a delegate.
- Not translatable is what a backtest without the platform cannot do: trained models (advise...), option chains
  (contract...), network calls, DLL functions. The error names it (kind "not_runnable").
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from pycparser import c_ast, c_parser

HERE = Path(__file__).resolve().parent
CPP = r"C:\Program Files\LLVM\bin\clang-cpp.exe"
HEADERS = ("default.c", "profile.c", "r.h", "contract.c", "stdio.h", "zorro.h", "eval.c", "evars.h", "windows.h",
           "strategy.h", "trading.h", "variables.h", "functions.h", "litec.h", "stdlib.h", "math.h", "string.h",
           "acknex.h", "mtlib.c", "ta.c", "indicators.c", "stooq.h", "time.h", "ctype.h", "Zorro.h", "zorrodll.cpp")
NOT_RUNNABLE = [
    (re.compile(r"^(adviseLong|adviseShort|advise|neural|predictSeason|frechet)$"), "needs a trained model"),
    (re.compile(r"^(contract\w*|combo\w*|comboLeg|optionChain)$"), "trades option chains"),
    (re.compile(r"^(http_\w+|ftp_\w+|loadLibrary|GetProcAddress|LoadLibrary\w*|Rstart|Rx|Rset|Rd|Ri|Rv|Rrun|pyStart|pyX|pySet"
                r"|pyVar|pyInt|pyVec|exec|DefineApi|ShellExecute|WinExec|CreateProcess|emailTo|email)$"),
     "calls the network or another program"),
    (re.compile(r"^(dataNew|dataLoad|dataParse|dataParseString|dataFind|dataSave|dataCol|dataVar|dataInt|dataStr|dataSet"
                r"|dataRow|dataFromQuandl|dataFromCSV|dataDownload|dataAppend\w*|dataCompress|dataClip|dataMerge|dataSort"
                r"|dataDelete|dataChart|dataFrom\w+|dataSaveCSV|dataSaveString)$"), "reads external data sets"),
]
KEYWORDS = {"is", "lock"}


class LiteCError(Exception):
    def __init__(self, message: str, kind: str = "translate"):
        super().__init__(message)
        self.kind = kind


# ------------------------------------------------------------------------------------------------ the shim's names
TYPES = {"double": "double", "int": "int", "long": "long", "bool": "bool", "string": "string", "void": "void",
         "Trade": "Trade", "Tmf": "Tmf", "object": "object", "Ptr<double>": "P<double>", "Ptr<int>": "P<int>",
         "Ptr<string>": "P<string>"}


def split_top(text: str, sep: str = ",") -> list[str]:
    out, depth, cur, quote = [], 0, "", ""
    for c in text:
        if quote:
            quote = "" if c == quote else quote
        elif c in "\"'":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == sep and depth == 0 and not quote:
            out.append(cur)
            cur = ""
        else:
            cur += c
    return out + [cur] if cur.strip() else out


class Api:
    """The public declarations of the shim, one per line."""

    def __init__(self, folder: Path):
        self.variables: dict[str, tuple[str, bool]] = {}       # name -> type, writable
        self.functions: dict[str, list[tuple[str, list[tuple[str, str | None]], str | None]]] = {}
        self.trade: dict[str, str] = {}
        for name in ("Api.cs", "Indicators.cs"):
            for line in (folder / name).read_text(encoding="utf-8").splitlines():
                self._line(line)
        inside = False
        for line in (folder / "Types.cs").read_text(encoding="utf-8").splitlines():
            inside = inside or "class Trade" in line
            m = re.match(r"\s+public (double|int|bool|string|Ptr<double>|Ptr<int>) ([^(;]*?)(;|=>|= new)", line) if inside else None
            if m:
                for part in m.group(2).split(","):
                    self.trade[part.split("=")[0].strip()] = TYPES[m.group(1)]

    def _line(self, line: str) -> None:
        m = re.match(r"      public (const |static |readonly )*((?:Ptr<\w+>|\w+)) (.*)$", line)
        if not m or m.group(2) not in TYPES:
            return
        kind, typ, rest = m.group(1) or "", TYPES[m.group(2)], m.group(3)
        f = re.match(r"@?(\w+)\((.*)$", rest)
        if f and not f.group(1).startswith("Z_"):
            depth, params = 1, ""
            for c in f.group(2):
                depth += (c == "(") - (c == ")")
                if depth == 0:
                    break
                params += c
            plist, more = [], None
            for p in split_top(params):
                p = p.strip()
                if p.startswith("params "):
                    more = TYPES[p.split()[1][:-2]]
                    continue
                head, _, default = p.partition("=")
                t, _, _n = head.strip().rpartition(" ")
                plist.append((TYPES[t], default.strip() or None))
            self.functions.setdefault(f.group(1), []).append((typ, plist, more))
            return
        if "=>" in rest or "{" in rest:
            name = re.match(r"\w+", rest).group(0)
            self.variables[name] = (typ, "set " in rest)
        else:
            for part in split_top(rest.rstrip().rstrip(";")):
                name = re.match(r"\w+", part.strip()).group(0)
                self.variables[name] = (typ, not kind)
        for name in [n for n in self.variables if n.startswith("Z_")]:
            del self.variables[name]


def api_folder() -> Path:
    for p in (HERE / "ZorroShim", HERE.parent.parent / "src" / "ZorroShim"):
        if (p / "Api.cs").exists():
            return p
    raise LiteCError("the shim's sources were not found")


# ------------------------------------------------------------------------------------------------ preprocessing
def clean(text: str) -> str:
    """Line ends, and a line break inside a string literal (lite-C takes it as part of the text)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    out, i, n = [], 0, len(text)
    while i < n:
        two = text[i:i + 2]
        if two in ("//", "/*"):
            end = text.find("\n" if two == "//" else "*/", i + 2)
            end = n if end < 0 else end if two == "//" else end + 2
            out.append(text[i:end])
            i = end
        elif text[i] == '"':
            end = i + 1
            while end < n and text[end] != '"':
                end += 2 if text[end] == "\\" else 1
            literal = text[i:end + 1]
            if "\n" in literal.replace("\\\n", "") and literal.count("\n") <= 5 and "#" not in literal and ";" not in literal:
                literal = re.sub(r"(?<!\\)\n", '\\\\n"\n"', literal)
            elif "\n" in literal.replace("\\\n", ""):
                literal, end = '"', i
            out.append(literal)
            i = end + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def drop_file_level_calls(code: str) -> tuple[str, list[str]]:
    """asset(...); outside of every function: nothing runs there, C has no such statement."""
    dropped, depth, out = [], 0, []
    for line in code.split("\n"):
        if depth == 0 and re.match(r"^\s*asset\s*\([^;{}]*\)\s*;\s*$", line):
            dropped.append(line.strip())
            line = ""
        bare = re.sub(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'', "", line)
        depth += bare.count("{") - bare.count("}")
        out.append(line)
    return "\n".join(out), dropped


def preprocess(text: str, headers: Path | None = None) -> str:
    text = re.sub(r"(?m)^(\s*#\s*include\s*[<\"])([^>\"]*)([>\"].*)$",
                  lambda m: m.group(1) + re.split(r"[\\/]", m.group(2))[-1] + m.group(3), text)
    # the line continuation of a macro must be the last character of its line
    text = re.sub(r"\\[ \t]+\n", "\\\\\n", text)
    pre = '#include "lite_c.h"\n#line 1 "script.c"\n' + text + "\n"
    own = ["-I", str(headers)] if headers else []
    r = subprocess.run([CPP, "-nostdinc", "-I", str(HERE / "include"), *own, "-x", "c", "-Wno-everything", "-"], input=pre,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if r.returncode:
        first = next((x for x in r.stderr.splitlines() if "error" in x), "?")
        raise LiteCError("preprocessor: " + first.strip()[:200])
    return "\n".join(x for x in r.stdout.splitlines() if not x.startswith("#pragma"))


class V:
    """A translated expression: code, type, precedence 1 = needs no parentheses, zero = the literal 0."""
    __slots__ = ("code", "type", "atom", "zero", "lvalue")

    def __init__(self, code: str, typ: str, atom: bool = True, zero: bool = False, lvalue: bool = False):
        self.code, self.type, self.atom, self.zero, self.lvalue = code, typ, atom, zero, lvalue

    @property
    def p(self) -> str:
        return self.code if self.atom else f"({self.code})"


INTS = ("int", "long", "bool")
NUMS = ("int", "long", "bool", "double")
SIZES = {"double": 8, "int": 4, "long": 8, "string": 1, "bool": 4}


def cs_type(t: str) -> str:
    return "Ptr<" + cs_type(t[2:-1]) + ">" if t.startswith("P<") else "S_" + t[7:] if t.startswith("struct:") else t


def elem(t: str) -> str:
    return t[2:-1]


def cs_string(s: str) -> str:
    out = '"'
    for c in s:
        if c in '"\\':
            out += "\\" + c
        elif c == "\n":
            out += "\\n"
        elif c == "\t":
            out += "\\t"
        elif c == "\r":
            out += "\\r"
        elif ord(c) < 32 or ord(c) > 126:
            out += f"\\u{ord(c):04x}" if ord(c) < 0x10000 else "?"
        else:
            out += c
    return out + '"'


def c_unescape(s: str) -> str:
    table = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}
    out, i = "", 0
    while i < len(s):
        if s[i] != "\\" or i + 1 >= len(s):
            out += s[i]
            i += 1
            continue
        c = s[i + 1]
        m = re.match(r"x([0-9a-fA-F]{1,2})", s[i + 1:])
        if m:
            out += chr(int(m.group(1), 16))
            i += 1 + len(m.group(0))
            continue
        out += table.get(c, c)
        i += 2
    return out


# ------------------------------------------------------------------------------------------------ the translator
def in_script(node) -> bool:
    return str(node.coord.file).endswith("script.c")


def from_platform(node) -> bool:
    """declared in one of the shim's own headers, not in the script or in a header beside it"""
    return (HERE / "include" / re.split(r"[\\/]+", str(node.coord.file))[-1]).is_file()


def only_reads(node) -> bool:
    """an expression with an array element at a computed place, without a call or an assignment"""
    seen, todo = False, [node]
    while todo:
        x = todo.pop()
        if isinstance(x, (c_ast.FuncCall, c_ast.Assignment)) or isinstance(x, c_ast.UnaryOp) and x.op in ("++", "--", "p++", "p--"):
            return False
        seen = seen or isinstance(x, c_ast.ArrayRef) and not isinstance(x.subscript, c_ast.Constant)
        todo += [c for _, c in x.children()]
    return seen


class Function:
    def __init__(self, name: str, result: str, params: list[tuple[str, str]], more: bool):
        self.name, self.result, self.params, self.more = name, result, params, more
        self.body = None


class Translator:
    def __init__(self, api: Api):
        self.api = api
        self.structs: dict[str, dict[str, str]] = {}
        self.typedefs: dict[str, str] = {}
        self.functions: dict[str, Function] = {}
        self.overloads: dict[tuple[str, int], Function] = {}   # a second function of the same name by its number of parameters
        self.globals: dict[str, tuple[str, str, bool]] = {}      # name -> (C# name, type, boxed)
        self.scopes: list[dict[str, tuple[str, str, bool]]] = []
        self.fields: list[str] = []
        self.init: list[str] = []
        self.locals: list[str] = []
        self.used: set[str] = set()
        self.sites = 0
        self.fn: Function | None = None
        self.taken: set[str] = set()
        self.api_used: set[str] = set()
        self.notes: list[str] = []
        self.temp = 0

    # ---------------------------------------------------------------------------------------------- errors, names
    @staticmethod
    def at(node) -> str:
        c = getattr(node, "coord", None)
        return f" (line {c.line})" if c else ""

    def fail(self, node, message: str, kind: str = "translate"):
        raise LiteCError(message + self.at(node), kind)

    def unique(self, base: str) -> str:
        name, n = base, 1
        while name in self.used:
            n += 1
            name = f"{base}_{n}"
        self.used.add(name)
        return name

    # ---------------------------------------------------------------------------------------------- types
    def typ(self, node) -> str:
        """The type of a declaration (arrays: the pointer type of their elements)."""
        if isinstance(node, c_ast.TypeDecl):
            return self.typ(node.type)
        if isinstance(node, c_ast.Typename):
            return self.typ(node.type)
        if isinstance(node, c_ast.IdentifierType):
            names = [n for n in node.names if n not in ("signed", "unsigned", "const", "volatile")]
            if not names:
                return "int"
            if names in (["long", "long"], ["long", "long", "int"]):
                return "long"
            n = names[0]
            base = {"void": "void", "char": "char", "short": "int", "int": "int", "long": "int", "float": "double",
                    "double": "double", "_Bool": "int", "bool": "int"}.get(n)
            if base:
                return base
            if n in LITEC_TYPES:
                return LITEC_TYPES[n]
            if n in self.typedefs:
                return self.typedefs[n]
            self.fail(node, f"unknown type {n}")
        if isinstance(node, c_ast.Struct):
            if node.decls:
                self.struct(node)
            if node.name in ("TRADE", "ASSET", "CONTRACT", "T1", "T6", "DATA"):
                return {"TRADE": "TradeValue"}.get(node.name) or self.fail(
                    node, f"the platform's struct {node.name} is not in the shim")
            return "struct:" + (node.name or "anon")
        if isinstance(node, c_ast.Enum):
            return "int"
        if isinstance(node, c_ast.PtrDecl):
            if isinstance(node.type, c_ast.FuncDecl):
                self.fail(node, "a function pointer variable")
            t = self.typ(node.type)
            if t == "char":
                return "string"
            if t == "TradeValue":
                return "Trade"
            if t == "void":
                return "voidptr"
            return f"P<{t}>"
        if isinstance(node, c_ast.ArrayDecl):
            t = self.typ(node.type)
            return "string" if t == "char" else f"P<{t}>"
        self.fail(node, f"unsupported type {type(node).__name__}")

    def var_type(self, node) -> str:
        t = self.typ(node)
        return "int" if t == "char" else t

    def struct(self, node) -> None:
        if node.name in self.structs or not node.decls:
            return
        fields: dict[str, str] = {}
        self.structs[node.name or "anon"] = fields
        lines = []
        for d in node.decls:
            if not isinstance(d, c_ast.Decl) or d.name is None:
                self.fail(node, "an unnamed member of a struct")
            t = self.var_type(d.type)
            fields[d.name] = t
            value = self.fresh(d.type, t)
            lines.append(f"   public {cs_type(t)} m_{d.name}" + (f" = {value}" if value else "") + ";")
        self.fields.append(f"public sealed class S_{node.name or 'anon'}")
        self.fields.append("{")
        self.fields += lines
        self.fields.append("}")

    def fresh(self, node, t: str) -> str | None:
        """The start value of a variable that is not 0 in C#: arrays and structs."""
        if isinstance(node, c_ast.ArrayDecl):
            inner = self.typ(node.type)
            if inner == "char":
                return '""'
            if node.dim is None:
                return None
            n = self.conv(self.expr(node.dim), "int", node)
            value = self.fresh(node.type, elem(t))
            return f"Ptr<{cs_type(elem(t))}>.Make({n}, () => {value})" if value else f"new {cs_type(t)}({n})"
        if t.startswith("struct:"):
            return f"new {cs_type(t)}()"
        return None

    # ---------------------------------------------------------------------------------------------- conversions
    def conv(self, v: V, to: str, node) -> str:
        t = v.type
        if t == to:
            return v.code
        if to == "object":
            return "null" if t in ("Tmf", "voidptr") else v.code
        if to == "double":
            if t in ("int", "long"):
                return v.code
            if t == "bool":
                return f"Lc.I({v.code})"
        elif to == "int":
            if t in ("double", "long", "bool"):
                return f"Lc.I({v.code})"
            if t == "Trade":
                return f"Z_IdOf({v.code})"
        elif to == "long":
            if t == "int":
                return v.code
            if t == "double":
                return f"Lc.L({v.code})"
            if t == "bool":
                return f"Lc.I({v.code})"
        elif to == "bool":
            return f"Lc.B({v.code})"
        elif to in ("string", "Trade", "Tmf"):
            if v.zero:
                return "null"
            if to == "Trade" and t in ("int", "long"):
                return f"Z_TradeOf({v.code})"
        elif to.startswith("P<"):
            if v.zero:
                return "default"
            if t.startswith("struct:") and elem(to) == t:
                return f"{cs_type(to)}.Of(1, {v.code})"
            if t.startswith("addr:") and elem(to) in ("int", "double"):
                return f"{cs_type(to)}.Of(1, {self.conv(V(v.code, t[5:]), elem(to), node)})"
        elif to == "voidptr":
            return v.code
        if t == "voidptr" and (to.startswith("P<") or to in ("string", "Trade")):
            self.fail(node, "an untyped pointer")
        self.fail(node, f"no conversion from {t} to {to}: {v.code[:60]}")

    def cost(self, v: V, to: str) -> int | None:
        t = v.type
        if t == to:
            return 0
        if to == "object":
            return 3
        if to in NUMS and t in NUMS:
            return 1 if to == "double" or (to == "long" and t == "int") else 2
        if v.zero and (to in ("string", "Trade", "Tmf") or to.startswith("P<")):
            return 2.5                    # a form that takes a number wins: crossOver(Series, 0)
        if (t, to) in (("Trade", "int"), ("int", "Trade")):
            return 4
        return None

    # ---------------------------------------------------------------------------------------------- expressions
    def expr(self, node) -> V:
        m = getattr(self, "x_" + type(node).__name__, None)
        if m is None:
            self.fail(node, f"unsupported expression {type(node).__name__}")
        return m(node)

    def cond(self, node) -> str:
        v = self.expr(node)
        return v.code if v.type == "bool" else f"Lc.B({v.code})"

    def x_Constant(self, node) -> V:
        t, s = node.type, node.value
        if t == "string":
            return V(cs_string(c_unescape(s[s.index('"') + 1:-1])), "string")
        if t == "char":
            return V(str(ord(c_unescape(s[s.index("'") + 1:-1])[:1] or "\0")), "int")
        if "float" in t or "double" in t:
            x = float(s.rstrip("fFlL"))
            r = repr(x)
            return V(r if any(c in r for c in ".en") else r + ".0", "double")
        digits = s.rstrip("uUlL")
        x = int(digits, 16) if digits.lower().startswith("0x") else int(digits, 2) if digits.lower().startswith("0b") else (
            int(digits, 8) if len(digits) > 1 and digits[0] == "0" and digits.isdigit() and "8" not in digits and "9" not in digits
            else int(digits))
        if x > 0xFFFFFFFF:
            return V(f"{x}L", "long")
        if x > 0x7FFFFFFF:
            return V(f"unchecked((int)0x{x:X})", "int")
        return V(str(x), "int", zero=x == 0)

    def lookup(self, name: str):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return self.globals.get(name)

    def local(self, name: str) -> bool:
        hit = next((scope[name] for scope in reversed(self.scopes) if name in scope), None)
        return hit is not None and not hit[0].startswith("s_")

    def x_ID(self, node) -> V:
        name = node.name
        hit = self.lookup(name)
        if hit:
            code, t, boxed = hit
            return V(f"{code}[0]" if boxed else code, t, lvalue=True)
        if name in self.functions:
            return V(name, "Tmf")
        if name in self.api.variables:
            self.api_used.add(name)
            t, writable = self.api.variables[name]
            return V(name, t, lvalue=writable)
        if name in self.api.functions:
            return V(name, "Tmf")
        self.refuse(node, name)
        self.fail(node, f"unknown name {name}", "unknown")

    def refuse(self, node, name: str) -> None:
        for pattern, reason in NOT_RUNNABLE:
            if pattern.match(name):
                self.fail(node, f"{name}: {reason}", "not_runnable")

    def address(self, node) -> V:
        """&x"""
        if isinstance(node, c_ast.ArrayRef):
            base = self.expr(node.name)
            index = self.conv(self.expr(node.subscript), "int", node)
            if base.type == "string":
                return V(f"Lc.Tail({base.code}, {index})", "string")
            return V(f"{base.p} + ({index})", base.type, False)
        if isinstance(node, c_ast.ID):
            hit = self.lookup(node.name)
            if hit and hit[2]:
                return V(hit[0], f"P<{hit[1]}>")
            if hit and (hit[1].startswith("struct:") or hit[1] == "string"):
                return V(hit[0], hit[1])
            if node.name in self.functions:
                return V(node.name, "Tmf")
            if node.name in self.api.variables and self.api.variables[node.name][0] in ("int", "double"):
                self.notes.append(f"[ADDRESS-SNAPSHOT] &{node.name}: its value at that moment")
                return V(node.name, "addr:" + self.api.variables[node.name][0])
        if isinstance(node, c_ast.UnaryOp) and node.op == "*":
            return self.expr(node.expr)
        self.fail(node, "the address of an expression that is not a variable of the script")

    def x_UnaryOp(self, node) -> V:
        op = node.op
        if op == "&":
            return self.address(node.expr)
        if op == "sizeof":
            return self.size_of(node)
        if op == "*":
            v = self.expr(node.expr)
            if v.type.startswith("P<"):
                return V(f"{v.p}[0]", elem(v.type), lvalue=True)
            if v.type == "string":
                return V(f"Lc.Ch({v.code}, 0)", "int")
            if v.type.startswith("struct:"):
                return v
            self.fail(node, f"* on {v.type}")
        v = self.expr(node.expr)
        if op == "!":
            return V("!" + (v.p if v.type == "bool" else f"Lc.B({v.code})"), "bool")
        if op in ("p++", "++") and v.type == "string" and v.lvalue:
            return V(f"{v.code} = Lc.Tail({v.code}, 1)", "string", False)
        if op in ("p++", "p--", "++", "--"):
            if v.type not in ("int", "long", "double") and not v.type.startswith("P<"):
                self.fail(node, f"{op} on {v.type}")
            self.need_lvalue(node, v)
            return V(f"{v.code}{op[1:]}" if op[0] == "p" else f"{op}{v.code}", v.type, False)
        if v.type not in NUMS:
            self.fail(node, f"{op} on {v.type}")
        if op == "~":
            return V("~" + (v.p if v.type in ("int", "long") else f"Lc.L({v.code})"), "long" if v.type != "int" else "int")
        code = self.conv(v, "int", node) if v.type == "bool" else v.p
        return V(f"{op}{code}" if op == "+" or not code.startswith("-") else f"-({code})", "int" if v.type == "bool" else v.type,
                 False, zero=v.zero)

    def size_of(self, node) -> V:
        e = node.expr
        if isinstance(e, c_ast.Typename):
            t = self.typ(e)
            return V(str(1 if t == "char" else SIZES.get(t, 8)), "int")
        v = self.expr(e)
        if v.type.startswith("P<"):
            return V(f"({v.p}.Length * {SIZES.get(elem(v.type), 8)})", "int")
        return V("100" if v.type == "string" else str(SIZES.get(v.type, 8)), "int")

    def need_lvalue(self, node, v: V) -> None:
        if not v.lvalue:
            self.fail(node, f"assignment to {v.code[:40]}, which the shim only reads")

    def x_Cast(self, node) -> V:
        t = self.var_type(node.to_type)
        v = self.expr(node.expr)
        if t == "voidptr" or v.type == "voidptr":
            return V(v.code, v.type if t == "voidptr" else t, v.atom, v.zero)
        if t == v.type:
            return v
        if t.startswith("P<") and v.type.startswith("P<"):
            self.fail(node, "a cast between pointer types")
        if t in ("int", "long") and v.type == "string":
            return V(f"Lc.I({v.p} != null)", "int")
        code = self.conv(v, t, node)
        if t == "double":
            code = f"(double)({code})"
        return V(code, t)

    def x_TernaryOp(self, node) -> V:
        a, b = self.expr(node.iftrue), self.expr(node.iffalse)
        t = a.type if a.type == b.type else "double" if "double" in (a.type, b.type) else (
            a.type if b.zero else b.type if a.zero else "long" if "long" in (a.type, b.type) else "int")
        return V(f"({self.cond(node.cond)} ? {self.conv(a, t, node)} : {self.conv(b, t, node)})", t)

    def x_ArrayRef(self, node) -> V:
        base = self.expr(node.name)
        index = self.conv(self.expr(node.subscript), "int", node)
        if base.type == "string":
            return V(f"Lc.Ch({base.code}, {index})", "int")
        if not base.type.startswith("P<"):
            self.fail(node, f"[] on {base.type}")
        return V(f"{base.p}[{index}]", elem(base.type), lvalue=True)

    def x_StructRef(self, node) -> V:
        if isinstance(node.name, c_ast.ID) and node.name.name == "g" and not self.lookup("g"):
            self.fail(node, f"the platform's global struct member g->{node.field.name}", "unknown")
        base = self.expr(node.name)
        t = base.type
        if t.startswith("P<struct:"):
            base, t = V(f"{base.p}[0]", elem(t)), elem(t)
        if t.startswith("struct:"):
            fields = self.structs.get(t[7:], {})
            if node.field.name not in fields:
                self.fail(node, f"unknown member {node.field.name}")
            return V(f"{base.p}.m_{node.field.name}", fields[node.field.name], lvalue=True)
        if t == "Trade":
            if node.field.name in self.api.trade:
                return V(f"{base.p}.{node.field.name}", self.api.trade[node.field.name])
            self.fail(node, f"the TRADE member {node.field.name} is not in the shim", "unknown")
        self.fail(node, f"member {node.field.name} of {t}")

    def x_BinaryOp(self, node) -> V:
        op = node.op
        if op in ("&&", "||"):
            # [BESIDE-THE-ARRAY] while(k > 0 && Seen[k-1] > x) reads one element beside the array on the platform, which
            # changes nothing: a right side that only reads elements is read when the left one leaves the answer open
            sign = op if only_reads(node.right) else op[0]
            return V(f"{self.operand(node.left)} {sign} {self.operand(node.right)}", "bool", False)
        a, b = self.expr(node.left), self.expr(node.right)
        if op == "-" and a.type == "string" and isinstance(node.left, c_ast.BinaryOp) and node.left.op == "+":
            # Text + n - k points into Text at n - k: a text here has lost what lies before its start
            back = c_ast.BinaryOp("-", node.left.right, node.right, node.coord)
            return self.x_BinaryOp(c_ast.BinaryOp("+", node.left.left, back, node.coord))
        if op in ("==", "!=", "<", ">", "<=", ">="):
            return self.compare(node, op, a, b)
        if a.type.startswith("P<") or b.type.startswith("P<"):
            if op in "+-" and a.type.startswith("P<") and b.type in NUMS:
                return V(f"{a.p} {op} {V(self.conv(b, 'int', node), 'int', b.atom).p}", a.type, False)
            if op == "+" and a.type in NUMS:
                return V(f"{b.p} + {V(self.conv(a, 'int', node), 'int', a.atom).p}", b.type, False)
            if op == "-" and a.type == b.type:
                return V(f"{a.p} - {b.p}", "int", False)
            self.fail(node, f"{a.type} {op} {b.type}")
        if a.type == "string" and op == "+" and b.type in NUMS:
            return V(f"Lc.Tail({a.code}, {self.conv(b, 'int', node)})", "string")
        if a.type not in NUMS or b.type not in NUMS:
            self.fail(node, f"{a.type} {op} {b.type}")
        if op in ("&", "|", "^", "<<", ">>"):
            t = "long" if "long" in (a.type, b.type) or "double" in (a.type, b.type) else "int"
            x = self.conv(a, t, node) if a.type != t else a.p
            y = self.conv(b, "int" if op in ("<<", ">>") else t, node) if b.type != t or op in ("<<", ">>") else b.p
            return V(f"{x} {op} ({y})" if op in ("<<", ">>") else f"{x} {op} {y}", t, False)
        t = "double" if "double" in (a.type, b.type) else "long" if "long" in (a.type, b.type) else "int"
        x = self.conv(a, "int", node) if a.type == "bool" else a.p
        y = self.conv(b, "int", node) if b.type == "bool" else b.p
        return V(f"{x} {op} {y}", t, False)

    def operand(self, node) -> str:
        v = self.expr(node)
        return v.p if v.type == "bool" else f"Lc.B({v.code})"

    def compare(self, node, op: str, a: V, b: V) -> V:
        if a.type in NUMS and b.type in NUMS:
            if a.type == "bool" and b.type == "bool" and op in ("==", "!="):
                return V(f"{a.p} {op} {b.p}", "bool", False)
            x = self.conv(a, "int", node) if a.type == "bool" else a.p
            y = self.conv(b, "int", node) if b.type == "bool" else b.p
            return V(f"{x} {op} {y}", "bool", False)
        if op in ("==", "!="):
            for u, w in ((a, b), (b, a)):
                if w.zero and u.type.startswith("P<"):
                    return V(("" if op == "==" else "!") + f"{u.p}.IsNull", "bool")
                if w.zero:
                    return V(f"{u.p} {op} null", "bool", False)
            if a.type == b.type:
                return V(f"{a.p} {op} {b.p}", "bool", False)
        self.fail(node, f"comparison of {a.type} with {b.type}")

    def x_Assignment(self, node) -> V:
        left = node.lvalue
        op = node.op
        # a character of a string: the string gets a new value
        if isinstance(left, c_ast.ArrayRef) or (isinstance(left, c_ast.UnaryOp) and left.op == "*"):
            target = self.expr(left.name if isinstance(left, c_ast.ArrayRef) else left.expr)
            if target.type == "string":
                index = self.conv(self.expr(left.subscript), "int", node) if isinstance(left, c_ast.ArrayRef) else "0"
                self.need_lvalue(node, target)
                if op != "=":
                    self.fail(node, f"{op} on a character")
                return V(f"{target.code} = Lc.ChSet({target.code}, {index}, {self.conv(self.expr(node.rvalue), 'int', node)})",
                         "string", False)
        v = self.expr(left)
        self.need_lvalue(node, v)
        r = self.expr(node.rvalue)
        if op == "=":
            if v.type.startswith("struct:"):
                self.fail(node, "assignment of a whole struct")
            return V(f"{v.code} = {self.conv(r, v.type, node)}", v.type, False)
        if v.type.startswith("P<") and op in ("+=", "-="):
            return V(f"{v.code} = {v.code} {op[0]} ({self.conv(r, 'int', node)})", v.type, False)
        if v.type == "string" and op == "+=":
            return V(f"{v.code} = Lc.Tail({v.code}, {self.conv(r, 'int', node)})", "string", False)
        if v.type not in ("int", "long", "double") or r.type not in NUMS:
            self.fail(node, f"{v.type} {op} {r.type}")
        if op in ("&=", "|=", "^=", "<<=", ">>="):
            if v.type == "double":
                return V(f"{v.code} = Lc.L({v.code}) {op[:-1]} ({self.conv(r, 'long', node)})", "double", False)
            return V(f"{v.code} {op} {self.conv(r, 'int' if op[0] in '<>' else v.type, node)}", v.type, False)
        if v.type != "double" and r.type == "double":
            whole = "Lc.I" if v.type == "int" else "Lc.L"
            return V(f"{v.code} = {whole}({v.code} {op[:-1]} {r.p})", v.type, False)
        return V(f"{v.code} {op} {self.conv(r, v.type, node) if r.type == 'bool' or (v.type, r.type) == ('int', 'long') else r.code}",
                 v.type, False)

    def x_ExprList(self, node) -> V:
        if len(node.exprs) == 1:
            return self.expr(node.exprs[0])
        self.fail(node, "the comma operator")

    # ---------------------------------------------------------------------------------------------- calls
    def x_FuncCall(self, node) -> V:
        if not isinstance(node.name, c_ast.ID):
            self.fail(node, "a call through a pointer")
        name = node.name.name
        args = list(node.args.exprs) if node.args else []
        if name in self.functions:
            return self.call_user(node, self.overloads.get((name, len(args)), self.functions[name]), args)
        special = getattr(self, "f_" + name, None)
        if special:
            return special(node, args)
        self.refuse(node, name)
        if name not in self.api.functions:
            self.fail(node, f"unknown function {name}", "unknown")
        self.api_used.add(name)
        return self.call_api(node, name, [self.expr(a) for a in args])

    def call_user(self, node, f: Function, args) -> V:
        if len(args) > len(f.params) and not f.more:
            self.fail(node, f"{f.name} is called with {len(args)} arguments, it has {len(f.params)}")
        out = [self.argument(self.expr(a), t, node) for a, (_, t) in zip(args, f.params)]
        for _, t in f.params[len(args):]:
            out.append("default" if t not in NUMS else "0")
        return V(f"u_{f.name}({', '.join(out)})", f.result)

    def argument(self, v: V, to: str, node) -> str:
        if to == "Tmf" and v.type == "Tmf":
            return self.delegate(node, v.code)
        if to == "P<double>" and v.type == "double":
            self.fail(node, "a number where a series is expected")
        return self.conv(v, to, node)

    def delegate(self, node, name: str) -> str:
        f = self.functions.get(name)
        if f is None:
            self.fail(node, f"the platform's function {name} as a trade management function")
        args = [self.conv(V(f"v[{i}]", "double"), t, node) for i, (_, t) in enumerate(f.params)]
        call = f"u_{name}({', '.join(args)})"
        if f.result == "void":
            return f"v => {{ {call}; return 0; }}"
        return f"v => {self.conv(V(call, f.result), 'int', node)}"

    def call_api(self, node, name: str, args: list[V]) -> V:
        best = None
        for result, params, more in self.api.functions[name]:
            need = sum(1 for _, d in params if d is None)
            if len(args) < need or (len(args) > len(params) and more is None):
                continue
            total, ok = 0, True
            for i, a in enumerate(args):
                c = self.cost(a, params[i][0] if i < len(params) else more)
                if c is None:
                    ok = False
                    break
                total += c
            total += (len(params) - len(args)) * 0.01 if len(args) < len(params) else 0
            if ok and (best is None or total < best[0]):
                best = (total, result, params, more)
        if best is None:
            self.fail(node, f"{name}({', '.join(a.type for a in args)}): no such form in the shim", "unknown")
        _, result, params, more = best
        code = [self.argument(a, params[i][0] if i < len(params) else more, node) for i, a in enumerate(args)]
        # a null argument needs its type where several forms exist
        for i, a in enumerate(args):
            if i < len(params) and code[i] in ("null", "default"):
                code[i] = f"({cs_type(params[i][0])}){code[i]}" if code[i] == "null" else f"default({cs_type(params[i][0])})"
        return V(f"{'@' if name in KEYWORDS else ''}{name}({', '.join(code)})", result)

    def texts(self, node, args) -> str:
        return "".join(", " + self.conv(self.expr(a), "object", node) for a in args)

    def f___tl(self, node, args) -> V:
        self.fail(node, "a trade loop outside of for()")

    def f_sprintf(self, node, args) -> V:
        v = self.expr(args[0])
        self.need_lvalue(node, v)
        return V(f"{v.code} = Lc.Format({self.conv(self.expr(args[1]), 'string', node)}{self.texts(node, args[2:])})", "string", False)

    def f_sprintf_s(self, node, args) -> V:
        return self.f_sprintf(node, [args[0]] + args[2:])

    def f_strcpy(self, node, args) -> V:
        v = self.expr(args[0])
        self.need_lvalue(node, v)
        return V(f"{v.code} = {self.conv(self.expr(args[1]), 'string', node)} ?? \"\"", "string", False)

    def f_strcpy_s(self, node, args) -> V:
        return self.f_strcpy(node, [args[0], args[-1]])

    def f_strncpy(self, node, args) -> V:
        v = self.expr(args[0])
        self.need_lvalue(node, v)
        return V(f"{v.code} = strmid({self.conv(self.expr(args[1]), 'string', node)}, 0, "
                 f"{self.conv(self.expr(args[2]), 'int', node)})", "string", False)

    def f_memcpy(self, node, args) -> V:
        """of text: the first n characters are overwritten, the rest stays"""
        v = self.expr(args[0])
        if v.type != "string":
            self.fail(node, f"memcpy on {v.type}")
        self.need_lvalue(node, v)
        n = self.conv(self.expr(args[2]), "int", node)
        return V(f"{v.code} = strmid({self.conv(self.expr(args[1]), 'string', node)}, 0, {n}) + strmid({v.code}, {n}, int.MaxValue)",
                 "string", False)

    def f_strcat(self, node, args) -> V:
        v = self.expr(args[0])
        self.need_lvalue(node, v)
        return V(f"{v.code} = {v.code} + {self.conv(self.expr(args[-1]), 'string', node)}", "string", False)

    f_strcat_s = f_strcat

    def f_memset(self, node, args) -> V:
        v = self.expr(args[0])
        if v.type == "string":
            self.need_lvalue(node, v)
            return V(f'{v.code} = ""', "string", False)
        if not v.type.startswith("P<") or elem(v.type) not in ("double", "int", "long"):
            self.fail(node, f"memset on {v.type}")
        n = self.conv(self.expr(args[2]), "int", node)
        return V(f"Lc.Fill({v.code}, ({cs_type(elem(v.type))})({self.expr(args[1]).code}), ({n}) / {SIZES[elem(v.type)]})", "void")

    def f_ref(self, node, args) -> V:
        n = self.conv(self.expr(args[1]), "int", node)
        return V(f"series({self.conv(self.expr(args[0]), 'double', node)})[{n}]", "double")

    def f_setf(self, node, args) -> V:
        v = self.expr(args[0])
        self.need_lvalue(node, v)
        flag = self.conv(self.expr(args[1]), "long", node)
        return V(f"{v.code} = " + self.conv(V(f"Lc.SetFlag({v.code}, {flag}, true)", "long"), v.type, node), v.type, False)

    def f_resf(self, node, args) -> V:
        v = self.expr(args[0])
        self.need_lvalue(node, v)
        flag = self.conv(self.expr(args[1]), "long", node)
        return V(f"{v.code} = " + self.conv(V(f"Lc.SetFlag({v.code}, {flag}, false)", "long"), v.type, node), v.type, False)

    def f_loop(self, node, args, assets: bool = False) -> V:
        self.sites += 1
        site = self.sites
        values = [self.expr(a) for a in args]
        if len(values) == 1 and values[0].type == "P<string>":
            return V(f"Z_LoopNext({site}, {'true' if assets else 'false'}, {values[0].code})", "string")
        if values and all(v.type in NUMS for v in values):
            return V(f"Z_LoopNumber({site}, {', '.join(v.code for v in values)})", "double")
        names = [self.conv(v, "string", node) for v in values if not v.zero]
        return V(f"Z_LoopNext({site}, {'true' if assets else 'false'}, new string[] {{ {', '.join(names)} }})", "string")

    f_of = f_loop

    def f_asset(self, node, args) -> V:
        self.api_used.add("asset")
        a = args[0] if args else None
        if isinstance(a, c_ast.FuncCall) and isinstance(a.name, c_ast.ID) and a.name.name in ("loop", "of"):
            v = self.f_loop(a, list(a.args.exprs) if a.args else [], True)
        elif a is None:
            self.fail(node, "asset() without a name")
        else:
            v = self.expr(a)
        return V(f"asset({self.conv(v, 'string', node)})", "bool")

    def f_malloc(self, node, args) -> V:
        return V(self.conv(self.expr(args[0]), "double", node), "voidptr")

    f_zalloc = f_malloc

    def f_free(self, node, args) -> V:
        return V("Lc.None()", "void")

    def f_sscanf(self, node, args) -> V:
        self.fail(node, "sscanf")

    def f_call(self, node, args) -> V:
        self.fail(node, "call(): a function scheduled for later")

    # ---------------------------------------------------------------------------------------------- statements
    def declare(self, d, scope: dict, static: bool) -> list[str]:
        name = d.name
        node = d.type
        if isinstance(node, c_ast.ArrayDecl) and node.dim is None and isinstance(d.init, c_ast.InitList):
            node.dim = c_ast.Constant("int", str(len(d.init.exprs)), d.coord)
        t = self.var_type(node)
        if t == "voidptr":
            self.fail(d, f"the untyped pointer {name}")
        boxed = name in self.taken and (t in ("int", "long", "double") or t.startswith("P<") and not isinstance(node, c_ast.ArrayDecl)
                                       and False)
        old = scope.get(name)
        if old and old[1] == t and old[2] == boxed:
            cs = old[0]
            again = True
        else:
            cs = self.unique(("s_" + self.fn.name + "_" if static and self.fn else "u_") + name)
            scope[name] = (cs, t, boxed)
            again = False
        start = self.fresh(node, t)
        decl = f"{cs_type(t)} {cs}"
        if boxed:
            decl, start = f"Ptr<{cs_type(t)}> {cs}", f"new Ptr<{cs_type(t)}>(1)"
        if not again:
            if static or self.fn is None:
                self.fields.append(f"private {decl};")
                self.init.append(f"{cs} = {start or 'default'};")
            else:
                self.locals.append(f"{decl} = {start or 'default'};")
        out = []
        if d.init is not None:
            out = self.initial(d, f"{cs}[0]" if boxed else cs, t, node)
        if static and self.fn and d.init is not None and any(self.local(n.name) for n in ids(d.init)):      # [FIRST-PASS] static var x = <a local>: set when the line is first reached
            self.fields.append(f"private bool {cs}_set;")
            return [f"if (!{cs}_set)", "{", f"   {cs}_set = true;"] + ["   " + x for x in out] + ["}"]
        if static or self.fn is None:
            self.init += out
            return []
        return out

    def initial(self, d, cs: str, t: str, node) -> list[str]:
        if isinstance(d.init, c_ast.InitList):
            if t.startswith("P<"):
                e = elem(t)
                out = []
                for i, x in enumerate(d.init.exprs):
                    if isinstance(x, c_ast.InitList):
                        inner = c_ast.Decl(None, None, None, None, None, None, x, None, d.coord)
                        out += self.initial(inner, f"{cs}[{i}]", e, None)
                    else:
                        out.append(f"{cs}[{i}] = {self.conv(self.expr(x), e, d)};")
                return out
            if t.startswith("struct:"):
                fields = self.structs[t[7:]]
                out = []
                for x, (n, ft) in zip(d.init.exprs, fields.items()):
                    if isinstance(x, c_ast.InitList):
                        self.fail(d, "a nested struct initializer")
                    out.append(f"{cs}.m_{n} = {self.conv(self.expr(x), ft, d)};")
                return out
            if len(d.init.exprs) == 1:
                return [f"{cs} = {self.conv(self.expr(d.init.exprs[0]), t, d)};"]
            self.fail(d, "an initializer list for a scalar")
        if t.startswith("P<") and isinstance(d.init, c_ast.FuncCall) and isinstance(d.init.name, c_ast.ID) and (
                d.init.name.name in ("malloc", "zalloc")):
            return [f"{cs} = Lc.Alloc<{cs_type(elem(t))}>({self.expr(d.init).code}, {SIZES.get(elem(t), 8)});"]
        v = self.expr(d.init)
        if t == "double" and v.type == "string" and isinstance(d.init, c_ast.Constant) and v.code.strip('"') in ZONES:
            self.notes.append(f"[ZONE-TEXT] {d.name} = {v.code}: a number set to a text, read as the zone of that name")
            v = V(v.code.strip('"'), "int")
        if t == "double" and v.type == "P<double>":
            self.fail(d, f"a series assigned to the number {d.name}")
        return [f"{cs} = {self.conv(v, t, d)};"]

    def body(self, node) -> list[str]:
        """A statement as a list of C# lines."""
        if node is None:
            return [";"]
        m = getattr(self, "s_" + type(node).__name__, None)
        if m:
            return m(node)
        v = self.expr(node)
        return [self.statement(node, v)]

    def statement(self, node, v: V) -> str:
        base = node
        if isinstance(base, c_ast.Assignment) or (isinstance(base, c_ast.UnaryOp) and base.op in ("p++", "p--", "++", "--")):
            return v.code + ";"
        if v.type == "void" or re.match(r"^@?\w+\(", v.code) and isinstance(base, c_ast.FuncCall):
            return v.code + ";"
        if isinstance(base, c_ast.FuncCall):
            return v.code + ";" if " = " in v.code.split("(")[0] else f"_ = {v.code};"
        return f"_ = {v.code};"

    def block(self, node) -> list[str]:
        self.scopes.append({})
        lines = self.body(node)
        self.scopes.pop()
        if isinstance(node, c_ast.Compound):
            return lines
        return ["{"] + ["   " + x for x in lines] + ["}"]

    def s_Compound(self, node) -> list[str]:
        self.scopes.append({})
        out = ["{"]
        for item in node.block_items or []:
            out += ["   " + x for x in self.body(item)]
        self.scopes.pop()
        return out + ["}"]

    def s_EmptyStatement(self, node) -> list[str]:
        return [";"]

    def s_Pragma(self, node) -> list[str]:
        return []

    def s_Typedef(self, node) -> list[str]:
        self.typedef(node)
        return []

    def s_Decl(self, node) -> list[str]:
        if isinstance(node.type, c_ast.FuncDecl):
            return []
        if node.name is None:
            self.typ(node.type)
            return []
        return self.declare(node, self.scopes[-1], "static" in (node.storage or []))

    def s_DeclList(self, node) -> list[str]:
        return [x for d in node.decls for x in self.s_Decl(d)]

    def s_If(self, node) -> list[str]:
        out = [f"if ({self.cond(node.cond)})"] + self.block(node.iftrue)
        if node.iffalse is not None:
            out += ["else"] + self.block(node.iffalse)
        return out

    def s_While(self, node) -> list[str]:
        c = node.cond
        if (isinstance(c, c_ast.FuncCall) and isinstance(c.name, c_ast.ID) and c.name.name in ("algo", "asset") and c.args
                and len(c.args.exprs) == 1 and isinstance(c.args.exprs[0], c_ast.Constant)):
            self.notes.append(f"[ONE-PASS] while({c.name.name}(one fixed name)): a loop() with one value is meant, it runs once")
            return [f"if ({self.cond(c)})"] + self.block(node.stmt)
        return [f"while ({self.cond(node.cond)})"] + self.block(node.stmt)

    def s_DoWhile(self, node) -> list[str]:
        body = self.block(node.stmt)
        return ["do"] + body + [f"while ({self.cond(node.cond)});"]

    def s_For(self, node) -> list[str]:
        if isinstance(node.init, c_ast.FuncCall) and isinstance(node.init.name, c_ast.ID) and node.init.name.name == "__tl":
            self.temp += 1
            kind = c_unescape(node.init.args.exprs[0].value[1:-1])
            return [f"foreach (var t_{self.temp} in Z_Loop({cs_string(kind)}))"] + self.block(node.stmt)
        self.scopes.append({})
        out = []
        if isinstance(node.init, c_ast.DeclList):
            out += self.s_DeclList(node.init)
        elif node.init is not None:
            out += [self.statement(e, self.expr(e)) for e in self.sequence(node.init)]
        cond = self.cond(node.cond) if node.cond is not None else ""
        step = ", ".join(self.statement(e, self.expr(e)).rstrip(";") for e in self.sequence(node.next)) if node.next is not None else ""
        out += [f"for (; {cond}; {step})"] + self.block(node.stmt)
        self.scopes.pop()
        return out

    @staticmethod
    def sequence(node) -> list:
        return list(node.exprs) if isinstance(node, c_ast.ExprList) else [node]

    def s_Break(self, node) -> list[str]:
        return ["break;"]

    def s_Continue(self, node) -> list[str]:
        return ["continue;"]

    def s_Return(self, node) -> list[str]:
        result = self.fn.result
        if node.expr is None:
            return ["return;" if result == "void" else "return default;"]
        v = self.expr(node.expr)
        if result == "void":
            return [self.statement(node.expr, v), "return;"]
        if v.type == "void":
            return [v.code + ";", "return default;"]
        return [f"return {self.conv(v, result, node)};"]

    def s_Goto(self, node) -> list[str]:
        self.fail(node, "goto")

    def s_Label(self, node) -> list[str]:
        self.fail(node, "a goto label")

    def s_Switch(self, node) -> list[str]:
        v = self.expr(node.cond)
        t = v.type if v.type in ("string", "long") else "int"
        items = node.stmt.block_items if isinstance(node.stmt, c_ast.Compound) else [node.stmt]
        labels, sections = [], []
        self.scopes.append({})
        for item in items or []:
            if not isinstance(item, (c_ast.Case, c_ast.Default)):
                if isinstance(item, c_ast.Decl):
                    self.s_Decl(item)
                    continue
                self.fail(item, "a statement in a switch before its first case")
            label = "default" if isinstance(item, c_ast.Default) else f"case {self.conv(self.expr(item.expr), t, item)}"
            lines = []
            for s in item.stmts or []:
                lines += self.body(s)
            labels.append(label)
            sections.append(lines)
        self.scopes.pop()
        out = [f"switch ({self.conv(v, t, node)})", "{"]
        for i, (label, lines) in enumerate(zip(labels, sections)):
            out.append(f"   {label}:")
            if not lines and i + 1 < len(labels):
                continue
            out += ["      " + x for x in lines]
            last = lines[-1].strip() if lines else ""
            if not re.match(r"^(break|return|continue|goto)\b", last):
                following = labels[i + 1] if i + 1 < len(labels) else None
                out.append(f"      goto {following};" if following else "      break;")
        return out + ["}"]

    # ---------------------------------------------------------------------------------------------- the file
    def typedef(self, node) -> None:
        if isinstance(node.type, c_ast.TypeDecl) and isinstance(node.type.type, c_ast.Struct):
            s = node.type.type
            if s.name is None:
                s.name = node.name
            self.struct(s)
        self.typedefs[node.name] = self.typ(node.type)

    def signature(self, decl) -> Function:
        fd = decl.type
        result = self.var_type(fd.type)
        params, more = [], False
        for p in fd.args.params if fd.args else []:
            if isinstance(p, c_ast.EllipsisParam):
                more = True
            elif isinstance(p, c_ast.ID):
                params.append((p.name, "double"))
            elif isinstance(p, c_ast.Typename):
                t = self.typ(p)
                if t != "void":
                    params.append(("", "int" if t == "char" else t))
            else:
                t = self.var_type(p.type) if not (isinstance(p.type, c_ast.PtrDecl) and isinstance(p.type.type, c_ast.FuncDecl)) else "Tmf"
                params.append((p.name, t))
        return Function(decl.name, result, params, more)

    def file(self, tree) -> str:
        defs = []
        for ext in tree.ext:
            if isinstance(ext, c_ast.FuncDef):
                f = self.signature(ext.decl)
                f.body = ext
                old = self.functions.get(f.name)
                if old is not None and old.body is not None and len(old.params) != len(f.params):
                    self.overloads[f.name, len(old.params)] = old
                self.functions[f.name] = f
                defs.append(f)
            elif isinstance(ext, c_ast.Decl) and isinstance(ext.type, c_ast.FuncDecl) and ext.name not in self.functions:
                f = self.signature(ext)
                self.functions[f.name] = f
            elif isinstance(ext, c_ast.Typedef):
                if not from_platform(ext) and ext.name not in LITEC_TYPES:
                    self.typedef(ext)
        defs = [f for f in defs if self.functions[f.name] is f or self.overloads.get((f.name, len(f.params))) is f]
        defs = self.reached(defs, tree)
        for f in self.functions.values():
            if f.body is None and f.name in self.api.functions:
                continue
        missing = [n for n, f in self.functions.items() if f.body is None]
        for n in missing:
            if n in self.api.functions:
                del self.functions[n]
        if "run" not in self.functions or self.functions["run"].body is None:
            raise LiteCError("no run() function", "no_strategy")
        self.taken = addresses(tree)
        for ext in tree.ext:
            if isinstance(ext, c_ast.Decl) and not isinstance(ext.type, c_ast.FuncDecl):
                if ext.name is None:
                    self.typ(ext.type)
                else:
                    self.declare(ext, self.globals, True)
        methods = []
        for f in defs:
            methods += self.function(f)
            methods.append("")
        for f in self.functions.values():
            if f.body is None and re.search(rf"\bu_{f.name}\(", "\n".join(methods)):
                raise LiteCError(f"{f.name}: a function without a body (a DLL's)", "not_runnable")
        out = ["using System;", "using QuantroLean.ZorroShim;", "", "public sealed class ZorroStrategy : ZorroScript", "{"]
        out += ["   " + x for x in self.fields] + [""]
        out += ["   public override void Z_Init()", "   {"] + ["      " + x for x in self.init] + ["   }", ""]
        out.append("   public override void Z_Run() { u_run(" + self.zeros("run") + "); }")
        if "main" in self.functions:
            out.append("   public override void Z_Main() { u_main(" + self.zeros("main") + "); }")
        if "tick" in self.functions:
            out += ["   public override void Z_Tick() { u_tick(" + self.zeros("tick") + "); }", "   public override bool Z_HasTick => true;"]
        if "manage" in self.functions:
            f = self.functions["manage"]
            call = f"u_manage({self.zeros('manage')})"
            out.append("   public override int Z_Manage() { " + (f"{call}; return 0;" if f.result == "void" else f"return {call};") + " }")
            out.append("   public override bool Z_HasManage => true;")
        out.append("")
        out += ["   " + x if x else "" for x in methods]
        return "\n".join(out + ["}", ""])

    def reached(self, defs: list[Function], tree) -> list[Function]:
        """[OWN-HEADERS] The functions of the script, and of the headers beside it those the script reaches: a header is
        often the author's whole toolbox, with functions for a broker or a chart no strategy here calls."""
        def names(node) -> set[str]:
            seen, todo = set(), [node]
            while todo:
                x = todo.pop()
                if isinstance(x, c_ast.ID):
                    seen.add(x.name)
                todo += [c for _, c in x.children()]
            return seen

        by_name: dict[str, list[Function]] = {}
        for f in defs:
            by_name.setdefault(f.name, []).append(f)
        # the functions the platform itself calls start a strategy whose rules stand in a header the script only sets up
        called = ("run", "main", "tick", "manage", "cleanup", "evaluate", "objective")
        todo = [f for f in defs if in_script(f.body) or f.name in called and not from_platform(f.body)]
        for ext in tree.ext:
            if isinstance(ext, c_ast.Decl) and not isinstance(ext.type, c_ast.FuncDecl):
                todo += [f for n in names(ext) for f in by_name.get(n, [])]
        keep: set[int] = set()
        while todo:
            f = todo.pop()
            if id(f) not in keep:
                keep.add(id(f))
                todo += [g for n in names(f.body) for g in by_name.get(n, [])]
        for f in defs:
            if id(f) not in keep and self.functions.get(f.name) is f:
                del self.functions[f.name]
        return [f for f in defs if id(f) in keep]

    def zeros(self, name: str) -> str:
        return ", ".join("default" for _ in self.functions[name].params)

    def function(self, f: Function) -> list[str]:
        self.fn = f
        self.locals = []
        self.used = {f"u_{n}" for n in self.functions}      # string Base = Base(): the variable gets another name than the function
        scope: dict[str, tuple[str, str, bool]] = {}
        params = []
        for name, t in f.params:
            cs = self.unique("p_" + (name or "x"))
            params.append(f"{cs_type(t)} {cs}")
            if name in self.taken and t in ("int", "long", "double"):
                box = self.unique("u_" + name)
                self.locals.append(f"var {box} = Ptr<{t}>.Of(1, {cs});")
                scope[name] = (box, t, True)
            else:
                scope[name] = (cs, t, False)
        self.scopes = [scope]
        body = self.s_Compound(f.body.body)
        self.scopes = []
        head = f"public {cs_type(f.result)} u_{f.name}({', '.join(params)})"
        out = [head, "{"] + ["   " + x for x in self.locals] + body[1:-1]
        if f.result != "void":
            out.append("   return default;")
        self.fn = None
        return out + ["}"]


LITEC_TYPES = {"var": "double", "vars": "P<double>", "string": "string", "function": "int", "BOOL": "int", "DWORD": "int",
               "WORD": "int", "byte": "int", "BYTE": "int", "__int64": "long", "HANDLE": "int", "HWND": "int", "TRADE": "TradeValue",
               "size_t": "int", "time_t": "int", "DATE": "double", "COLOR": "int", "ulong": "int", "uint": "int", "fixed": "double"}


ZONES = ("UTC", "GMT", "WET", "CET", "ET", "EST", "CST", "AEST", "AEDT", "JST")


def ids(tree) -> list:
    out = [tree] if isinstance(tree, c_ast.ID) else []
    for _, child in tree.children():
        out += ids(child)
    return out


def addresses(tree) -> set[str]:
    names = set()

    class Visit(c_ast.NodeVisitor):
        def visit_UnaryOp(self, node):
            if node.op == "&" and isinstance(node.expr, c_ast.ID):
                names.add(node.expr.name)
            self.generic_visit(node)

    Visit().visit(tree)
    return names


def translate(text: str, headers: Path | None = None) -> tuple[str, dict]:
    """The C# text of a script and a report (api: the platform names it uses); headers: a folder with the header files of
    the script's own repository. Raises LiteCError."""
    if re.search(r"\{\{\s*\w+\s*\}\}", text):
        raise LiteCError("a template with {{placeholders}}", "no_strategy")
    source = clean(text)
    code, dropped = drop_file_level_calls(preprocess(source, headers) if headers else preprocess(source))
    try:
        tree = c_parser.CParser().parse(code, filename="script.c")
    except LiteCError:
        raise
    except Exception as e:  # noqa: BLE001 - pycparser's ParseError has moved between its versions
        raise LiteCError(f"parser: {str(e)[:200]}")
    t = Translator(Api(api_folder()))
    cs = t.file(tree)
    notes = [f"[FILE-LEVEL] {x} stands outside of every function and does nothing" for x in dropped] + t.notes
    return cs, {"api": sorted(t.api_used), "functions": sorted(t.functions), "notes": sorted(set(notes))}


def main() -> int:
    text = Path(sys.argv[1]).read_text(encoding="utf-8-sig", errors="replace")
    try:
        cs, report = translate(text)
    except LiteCError as e:
        print(f"{e.kind}: {e}")
        return 1
    Path(sys.argv[2]).write_text(cs, encoding="utf-8", newline="\n")
    print("ok:", ", ".join(report["api"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
