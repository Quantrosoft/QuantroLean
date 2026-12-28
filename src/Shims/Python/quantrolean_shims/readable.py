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
"""[READABLE-SOURCE] A corpus file that Python cannot parse although its strategy is whole: the text around the code is
taken away or old spelling is written the new way, and the worker runs the result. Only for files that do not parse,
only when the result does, and nothing that would invent or change a rule:

- "fence": the code sits in a Markdown block (```python ... ```) of a chat answer saved as .py: the longest block that
  parses, after the steps below if need be
- "shell": lines a terminal wrote into the file (the kubectl / cat command it was printed with, "cat: x: No such file or
  directory" behind the last line) and notebook lines (%matplotlib inline, !pip install, pip install) go
- "spaces": invisible characters a web page left between the words (no-break spaces, byte order marks) and the blanks in
  front of the first statement go
- "zeros": numbers with leading zeros, SetStartDate(2013, 01, 07), which Python 3 refuses
- "excepts": `except ValueError, TypeError:`, which Python 3.14 reads as both types; Python 2 called the exception by the
  second name, so only where every name is one of an exception (its last part starts with a capital letter and is no single one)
- "quote": a closing quote written twice in a line of settings, "API_KEY": "text"",
- "python2": print statements, `except X, e`, `raise X, text`, <>; xrange, unicode, basestring, long, raw_input and
  reduce exist again while the file runs
- "digit": a class whose name starts with a digit (class 05_Bands(IStrategy)) gets an S in front
- "end": a text cut off behind the last class (an answer that hit its length limit while it printed the results) loses
  its unfinished last statement

A file that is cut off inside a class or function, has a line missing or a merge conflict stays as it is. Line numbers
stay those of the original file. The modules a file imports from its own repository are read the same way, each at
its import (readable_modules).

[AUTHOR-SLIPS] lean_slips, for Lean algorithms that parse but name one thing Lean does not take where only one thing can
be meant, so that Initialize ends there in the original as well (the step is listed in the result):

- "resolution": the resolution in the place of the moving average type, self.rsi(symbol, 14, Resolution.DAILY): Lean's
  signature is (symbol, period, movingAverageType, resolution, selector). It becomes resolution=Resolution.DAILY
- "brokerage": a BrokerageName that does not exist: PAPER_BROKERAGE (the default is the paper one), ZERODHA_BROKERAGE,
  INTERACTIVE_BROKERS, and BrokerageModel.QuantConnectBrokerage"""
from __future__ import annotations

import ast
import importlib.machinery
import os
import re
import sys
import warnings

FENCE = re.compile(r"^[ \t]*```[ \t]*(?:python3?|py)?[ \t]*$", re.I)
SHELL = re.compile(r"^\s*(?:kubectl\s|pip3?\s+install\b|conda\s+install\b|[%!]\s*\w|\$\s+\w)")
CAT = re.compile(r"cat: [^\n]*: No such file or directory")
ZEROS = re.compile(r"(?<![\w.])0+(?=[1-9]\d*(?![\w.]))|(?<![\w.])0+(?=0(?![\w.]))")
PRINT = re.compile(r"^(\s*|.*?[:;]\s+)print(?=[ \t'\"])[ \t]*(?![(>])(.*)$")
EXCEPTS = re.compile(r"^(\s*except)\s+((?:\w+\.)*[A-Z]\w{2,}(?:\s*,\s*(?:\w+\.)*[A-Z]\w{2,})+)\s*:", re.M)
QUOTE = re.compile(r"""^(\s*(?:(["'])[^"']*\2\s*:|\w+\s*=)\s*(["'])[^"'\\]*\3)\3(\s*,?\s*(?:\#.*)?)$""")
EXCEPT = re.compile(r"^(\s*except\s+(?:\([^)]*\)|[\w.]+))\s*,\s*(\w+)\s*:")
NOT_EQUAL = re.compile(r"""('[^']*'|"[^"]*"|#.*)|<>""")
ABOVE = re.compile(r"\s*(?:#|import\b|from\b|def\b|class\b|@|['\x22]|\w+\s*=)")
CODE = re.compile(r"^\s*(?:class|def|import|from)\s|^[A-Za-z_]\w*\s*=", re.M)
RAISE = re.compile(r"^(\s*raise\s+[\w.]+)\s*,\s*(.+?)\s*$")


def parses(text: str) -> bool:
    return _fault(text) is None


def _fault(text: str):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(text)
    except SyntaxError as e:
        return e
    except (ValueError, RecursionError, MemoryError) as e:
        return SyntaxError(str(e))
    return None


def _shell(text: str) -> str:
    out = []
    for line in text.split("\n"):
        cut = CAT.search(line)
        line = line[:cut.start()] if cut else line
        out.append("" if SHELL.match(line) else line)
    return "\n".join(out)


def _preface(text: str) -> str:
    """words in Chinese or Japanese above the first line of code, as sites put them over a shared strategy"""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if any(ord(c) > 0x2E80 for c in line) and not ABOVE.match(line):
            lines[i] = "# " + line
        elif line.strip():
            break
    return "\n".join(lines)


def _spaces(text: str) -> str:
    text = text.replace(chr(0xA0), " ")
    for c in (0xFEFF, 0x200B, 0x200C, 0x200D, 0x200E, 0x2060):
        text = text.replace(chr(c), "")
    e, lines = _fault(text), text.split("\n")
    first = next((i for i, line in enumerate(lines) if line.strip() and not line.lstrip().startswith("#")), None)
    if e is not None and "unexpected indent" in (e.msg or "") and first is not None and e.lineno == first + 1:
        lines[first] = lines[first].lstrip()
    return "\n".join(lines)


def _zeros(text: str) -> str:
    lines = text.split("\n")
    for _ in range(200):
        e = _fault("\n".join(lines))
        if e is None or "leading zeros" not in (e.msg or "") or not e.lineno:
            break
        new = ZEROS.sub("", lines[e.lineno - 1])
        if new == lines[e.lineno - 1]:
            break
        lines[e.lineno - 1] = new
    return "\n".join(lines)


def _excepts(text: str) -> str:
    return EXCEPTS.sub(r"\1 (\2):", text)


def _quote(text: str) -> str:
    lines = text.split("\n")
    for _ in range(20):
        e = _fault("\n".join(lines))
        if e is None or "unterminated string" not in (e.msg or "") or not e.lineno:
            break
        new = QUOTE.sub(r"\1\4", lines[e.lineno - 1])
        if new == lines[e.lineno - 1]:
            break
        lines[e.lineno - 1] = new
    return "\n".join(lines)


def _python2(text: str) -> str:
    e = _fault(text)
    if e is None or not re.search(r"Missing parentheses|multiple exception types|invalid syntax|inconsistent use of tabs|"
                                  r"unindent|leading zeros|unexpected indent|expected 'else' after 'if'", e.msg or ""):
        return text
    if not re.search(r"(?:^|[;:])\s*print\s+[^(\s]|^\s*except\s+[\w.()]+\s*,|<>|\bxrange\(", text, re.M):
        return text
    out = []
    for line in text.expandtabs(8).split("\n"):
        if re.match(r"\s*print\s*$", line):
            line = line.rstrip() + "()"
        m = PRINT.match(line)
        if m and not line.lstrip().startswith("#"):
            line = f"{m.group(1)}{_print(m.group(2).rstrip())}"
        line = RAISE.sub(r"\1(\2)", EXCEPT.sub(r"\1 as \2:", line))
        out.append(NOT_EQUAL.sub(lambda m: m.group(1) or "!=", line))
    return "\n".join(out)


def _print(what: str) -> str:
    """the arguments of a print statement as a call; a comment or a further statement behind them stays behind"""
    for end in [len(what)] + [i for i, c in enumerate(what) if c in "#;"][::-1]:
        call = f"print({what[:end].rstrip().rstrip(',')})"
        if "#" not in what[:end] or end == len(what):
            if parses(call):
                return call + ("  " + what[end:] if what[end:] else "")
    return f"print({what})"      # goes on in the next line


def _digit(text: str) -> str:
    for name in re.findall(r"^class\s+(\d\w*)\s*[(:]", text, re.M):
        text = re.sub(r"(?<![\w.])%s(?!\w)" % name, "S" + name, text)
    return text


def _end(text: str) -> str:
    lines = text.rstrip().split("\n")
    e = _fault(text)
    if e is None or len(lines) < 20 or re.search("unexpected indent|unindent", e.msg or ""):
        return text      # wrongly indented is not cut off
    for k in range(1, 16):
        kept = "\n".join(lines[:-k])
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                body = ast.parse(kept).body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        first = next((x for x in lines[-k:] if x.strip()), "")
        inside = body and isinstance(body[-1], (ast.ClassDef, ast.FunctionDef)) and first[:1] in (" ", "\t")
        return text if inside or not any(isinstance(n, ast.ClassDef) for n in body) else kept
    return text


STEPS = (("preface", _preface), ("shell", _shell), ("spaces", _spaces), ("zeros", _zeros), ("excepts", _excepts), ("quote", _quote), ("python2", _python2), ("zeros", _zeros), ("digit", _digit), ("end", _end))


def _steps(text: str) -> tuple:
    done = []
    for name, step in STEPS:
        if parses(text):
            break
        new = step(text)
        if new != text:
            text = new
            done += [name] if name not in done else []
    return (text, done) if parses(text) else (None, [])


def readable(text: str) -> tuple:
    """(the text Python can parse, the steps it took), (None, []) when it cannot be read; no steps for a file that parses"""
    if parses(text):
        return text, []
    fixed, done = _steps(text)
    if fixed is not None and CODE.search(fixed):
        return fixed, done
    lines = text.split("\n")
    marks = [i for i, line in enumerate(lines) if FENCE.match(line)]
    blocks = []
    for k, a in enumerate(marks):
        b = marks[k + 1] if k + 1 < len(marks) else len(lines)
        body, how = _steps("\n" * (a + 1) + "\n".join(lines[a + 1:b]))
        if body is not None and CODE.search(body):
            blocks.append((b - a, -a, body, how))
    if blocks:
        _, _, body, how = max(blocks)
        return body, ["fence"] + how
    return None, []


# [AUTHOR-SLIPS] QCAlgorithm's indicator methods with a moving average type: its place; the resolution and the selector follow
AVERAGE_PLACE = {"abands": 3, "ao": 3, "apo": 3, "atr": 2, "bb": 3, "cci": 2, "cks": 4, "dem": 2, "fi": 2, "kch": 3, "kst": 10,
                 "macd": 4, "ppo": 3, "rsi": 2, "rvi": 2, "sobv": 2, "srsi": 5, "stc": 4, "str": 3, "tsi": 4}
BROKERAGES = {"PAPER_BROKERAGE": "DEFAULT", "PaperBrokerage": "Default", "ZERODHA_BROKERAGE": "ZERODHA",
              "ZerodhaBrokerage": "Zerodha", "INTERACTIVE_BROKERS": "INTERACTIVE_BROKERS_BROKERAGE",
              "InteractiveBrokers": "InteractiveBrokersBrokerage"}


def lean_slips(text: str) -> tuple:
    """[AUTHOR-SLIPS] (text, steps) of a Lean algorithm; (text, []) when there is none"""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return text, []
    raw = text.encode("utf-8")
    starts = [0]
    for line in raw.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    edits, steps = [], set()        # (from, to, bytes)

    def at(line, col):
        return starts[line - 1] + col

    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            place = AVERAGE_PLACE.get(n.func.attr.lower())
            if place is None or len(n.args) <= place or any(k.arg in ("resolution", None) for k in n.keywords):
                continue
            names = [ast.unparse(a) for a in n.args[place:]]
            if any(isinstance(a, ast.Starred) for a in n.args) or not names[0].startswith("Resolution.") or \
                    len(names) > 2 or len(names) == 2 and not names[1].startswith("Field."):
                continue
            for a, key in zip(n.args[place:], (b"resolution=", b"selector=")):
                edits.append((at(a.lineno, a.col_offset), at(a.lineno, a.col_offset), key))
            steps.add("resolution")
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            end = at(n.end_lineno, n.end_col_offset)
            if n.value.id == "BrokerageName" and n.attr in BROKERAGES:
                edits.append((end - len(n.attr), end, BROKERAGES[n.attr].encode()))
                steps.add("brokerage")
            elif n.value.id == "BrokerageModel" and n.attr == "QuantConnectBrokerage":
                edits.append((at(n.lineno, n.col_offset), end, b"BrokerageName.Default"))
                steps.add("brokerage")
    for a, b, new in sorted(edits, reverse=True):
        raw = raw[:a] + new + raw[b:]
    return raw.decode("utf-8"), sorted(steps)


def use_readable(file: str, run_dir: str, slips=None) -> tuple:
    """(the path the worker runs, the steps taken): the file itself, or its readable text under the same name in run_dir.
    slips: a function text -> (text, steps) for a text that parses (lean_slips)"""
    with open(file, encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    fixed, done = readable(text)
    if slips is not None:
        fixed, more = slips(fixed if done else text)
        done = done + more
    if not done:
        return file, []
    path = os.path.join(os.path.abspath(run_dir), os.path.splitext(os.path.basename(file))[0] + ".py")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(fixed)
    if "python2" in done:
        python2_names()
    return path, done


SETTINGS = set()    # names of settings modules (credentials) whose missing names answer everything: a file the author keeps to himself
SLIPS = [None]      # a function text -> (text, steps) every module of the repository goes through too, as use_readable's


class _Loader(importlib.machinery.SourceFileLoader):
    """a module file that does not parse is compiled from its readable text; its numpy is the one the strategy file gets"""

    def exec_module(self, module):
        super().exec_module(module)
        from quantrolean_shims.compat import numpy1_view
        numpy1_view(module)
        if module.__name__.split(".")[-1].lower() in SETTINGS and not hasattr(module, "__getattr__"):
            from quantrolean_shims.quiet import Quiet

            def missing(name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return Quiet(name)
            module.__getattr__ = missing

    def source_to_code(self, data, path, *, _optimize=-1):
        if SLIPS[0] is not None:
            fixed, done = SLIPS[0](bytes(data).decode("utf-8-sig", "replace"))
            data = fixed.encode("utf-8") if done else data
        try:
            return super().source_to_code(data, path, _optimize=_optimize)
        except SyntaxError:
            fixed, done = readable(bytes(data).decode("utf-8-sig", "replace"))
            if not done:
                raise
            if "python2" in done:
                python2_names()
            return super().source_to_code(fixed.encode("utf-8"), path, _optimize=_optimize)


def readable_modules(folder: str) -> None:
    """modules below this folder of the search path load through _Loader; nothing else changes"""
    root = os.path.normcase(os.path.abspath(folder))

    def hook(path):
        p = os.path.normcase(os.path.abspath(path or "."))
        if p != root and not p.startswith(root + os.sep) or not os.path.isdir(p):
            raise ImportError("not below " + folder, path=path)
        return importlib.machinery.FileFinder(path, (_Loader, importlib.machinery.SOURCE_SUFFIXES))

    sys.path_hooks.insert(0, hook)
    for p in [p for p in sys.path_importer_cache if os.path.normcase(os.path.abspath(p)).startswith(root)]:
        del sys.path_importer_cache[p]


def python2_names() -> None:
    """the built-in names of Python 2 that Python 3 dropped or moved"""
    import builtins
    import functools
    for name, value in (("xrange", range), ("unicode", str), ("basestring", str), ("long", int), ("raw_input", input),
                        ("reduce", functools.reduce)):
        if not hasattr(builtins, name):
            setattr(builtins, name, value)
