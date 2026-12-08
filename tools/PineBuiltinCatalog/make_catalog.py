# MIT License
# Copyright (c) 2025 Quantrosoft Pte. Ltd.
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
"""Generate the Pine compiler's built-in catalog (builtins.generated.txt) from a machine-readable Pine v6 reference.

Input is `Pine_Script_Documentation/pineDocs.json` of the MIT-licensed VS Code extension frizLabz-FFriZz/PineScript-v6-vscode
(TradingView's Pine v6 reference as data, April 2025). Only names, parameter names, types and the overload lines are taken;
descriptions and examples are not. The source lists every function once with the parameters of all its overloads merged,
so the overloads are rebuilt from the `syntax` lines (one line per overload) and each parameter's type is looked up by
name in the merged list. What the source cannot express (generic signatures such as `array.get<T>`, overloads it misses,
version-specific parameters) is written by hand in builtins.manual.txt, whose entries replace the generated ones of the
same name; this script never touches that file.

Type spellings are normalised to the catalog grammar (see src/Pine/PineCompiler/Builtins/BuiltinCatalog.cs): a
qualifier (`const`, `input`, `simple`, `series`), then a type or a union `int|float`; everything the grammar cannot express
becomes `any`, which the binder accepts and propagates without checking. A function's result has no qualifier ("follows
its arguments") when the source lists a `const` variant of the result type and the function is a root function or in
math, str, color, timeframe, ticker or syminfo (input and the time functions keep the qualifier written in the source;
a published script passes the result of `timeframe.in_seconds()` as a simple timeframe). A parameter is optional
when the source marks it so or its reference text calls it optional or names its default; within one overload line no
required parameter follows an optional one.

    python -I make_catalog.py <pineDocs.json> <out builtins.generated.txt>
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

QUALIFIERS = ("const", "input", "simple", "series")
PRIMITIVES = ("int", "float", "bool", "string", "color", "void", "na")
ANY_WORDS = {"any", "type", "valueType", "keyType", "<type>", "<array_type>", "<matrix_type>", "null", "object"}
FOLLOWING_NAMESPACES = ("math.", "str.", "color.", "timeframe.", "ticker.", "syminfo.")
NOT_FOLLOWING = {"input", "time", "time_close", "timestamp", "na"}
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*(\.[A-Za-z_][A-Za-z_0-9]*)*$")


def split_top(text: str, sep: str) -> list[str]:
    """Split at `sep` outside <>, [] and ()."""
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch in "<[(":
            depth += 1
        elif ch in ">])":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts]


def norm_atom(atom: str) -> str | None:
    """One member of a union in catalog grammar, or None when it cannot be expressed."""
    a = atom.strip()
    if not a:
        return None
    if a in ANY_WORDS:
        return "any"
    if a in PRIMITIVES:
        return a
    if a.endswith("[]"):
        inner = norm_type(a[:-2])
        return f"array<{inner}>" if inner else None
    m = re.fullmatch(r"(array|matrix)<(.+)>", a)
    if m:
        inner = norm_type(m.group(2))
        return f"{m.group(1)}<{inner}>" if inner else None
    m = re.fullmatch(r"map<(.+)>", a)
    if m:
        kv = split_top(m.group(1), ",")
        if len(kv) != 2:
            return "map<any, any>"
        k, v = norm_type(kv[0]), norm_type(kv[1])
        return f"map<{k or 'any'}, {v or 'any'}>"
    if a in ("array", "matrix"):
        return f"{a}<any>"
    if a.startswith("[") and a.endswith("]"):
        items = [norm_qtype(x) for x in split_top(a[1:-1], ",")]
        if any(i is None for i in items):
            return None
        return "[" + ", ".join(items) + "]"
    if NAME_RE.match(a):
        return a
    return None


def norm_type(text: str) -> str | None:
    """A type or union without qualifier; `any` absorbs a union."""
    members = []
    for part in split_top(text.replace("/", "|"), "|"):
        n = norm_atom(part)
        if n is None:
            return None
        if n not in members:
            members.append(n)
    if not members:
        return None
    if "any" in members:
        return "any"
    return "|".join(members)


def norm_qtype(text: str | None) -> str:
    """`[qualifier ]type` in catalog grammar; `any` when the spelling cannot be expressed."""
    if text is None:
        return "any"
    t = text.strip()
    if "[val" in t or "<open" in t or "<variable>" in t or "tuple[" in t:
        return "any"
    qual = ""
    first = t.split(" ", 1)[0]
    if first in QUALIFIERS and " " in t:
        qual, t = first, t.split(" ", 1)[1].strip()
    typ = norm_type(t)
    if typ is None:
        return "any"
    return f"{qual} {typ}" if qual and typ != "any" else typ


OPTIONAL_WORDING = re.compile(r"\boptional\b|\bdefault (value )?is\b|\bthe default is\b", re.IGNORECASE)


def says_optional(arg: dict) -> bool:
    """True when the reference text of a parameter calls it optional or names its default."""
    text = " ".join(v for k, v in arg.items() if isinstance(v, str) and k not in ("name", "displayType", "type"))
    return bool(OPTIONAL_WORDING.search(text))


def parse_syntax_line(line: str) -> tuple[str, list[str], str] | None:
    """`name(p1, p2, ...) → ret` -> (name, params, ret); None when the line is not a call signature."""
    m = re.match(r"^\s*([A-Za-z_][\w.]*)\s*\((.*)\)\s*(?:→\s*(.*))?$", line.strip())
    if not m:
        return None
    params = [p for p in split_top(m.group(2), ",") if p]
    return m.group(1), params, (m.group(3) or "").strip()


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    raw = src.read_bytes()
    doc = json.loads(raw.decode("utf-8"))

    def docs(section: str) -> list[dict]:
        return [e for blk in doc.get(section, []) for e in blk.get("docs", [])]

    lines: list[str] = []
    skipped: list[str] = []
    named_types: set[str] = set()

    def note_types(t: str) -> None:
        for w in re.findall(r"[A-Za-z_][\w.]*", t):
            if w not in PRIMITIVES and w not in QUALIFIERS and w not in ("any", "array", "matrix", "map"):
                named_types.add(w)

    for e in sorted(docs("variables"), key=lambda x: x["name"]):
        t = norm_qtype(e.get("displayType") or e.get("type"))
        note_types(t)
        lines.append(f"var {e['name']}: {t}")
    for e in sorted(docs("constants"), key=lambda x: x["name"]):
        t = norm_qtype(e.get("displayType") or e.get("type"))
        t = t.split(" ", 1)[1] if t.split(" ", 1)[0] in QUALIFIERS else t
        note_types(t)
        lines.append(f"const {e['name']}: {t}")

    for e in sorted(docs("functions"), key=lambda x: x["name"]):
        name = e["name"]
        if "<" in name:
            skipped.append(f"{name}: generic, written in builtins.manual.txt")
            continue
        args = {a.get("name", ""): a for a in e.get("args", [])}
        variadic_arg = next((a for n, a in args.items() if "..." in n), None)
        rets = e.get("returnedTypes") or []
        follows = (any(str(r).startswith("const ") for r in rets) and name not in NOT_FOLLOWING
                   and (name.startswith(FOLLOWING_NAMESPACES) or "." not in name))
        overloads = [parse_syntax_line(l) for l in e.get("syntax", "").split("\n") if l.strip()]
        overloads = [o for o in overloads if o is not None and o[0] == name]
        if not overloads:
            skipped.append(f"{name}: no call signature in the source")
            continue
        for _, params, ret in overloads:
            out_params = []
            for i, p in enumerate(params):
                if p == "...":
                    if out_params and not out_params[-1].startswith("..."):
                        out_params[-1] = "..." + out_params[-1].replace("?:", ":")
                    continue
                pname = p.split("=", 1)[0].strip()
                a = args.get(pname)
                if a is None and variadic_arg is not None and re.fullmatch(r"\w+\d+", pname):
                    a = variadic_arg
                ptype = norm_qtype(a.get("displayType") if a else None)
                note_types(ptype)
                # Within one overload no required parameter follows an optional one; the source marks some
                # parameters required that are not (plotshape's location and text), this rule clears those, and so
                # does the reference's own wording ("An optional parameter", "Optional argument", "The default is").
                optional = ((a is not None and (a.get("required") is False or says_optional(a)))
                            or any("?" in q for q in out_params))
                out_params.append(f"{pname}{'?' if optional else ''}: {ptype}")
            rtype = norm_qtype(ret) if ret else "any"
            if follows:
                first = rtype.split(" ", 1)[0]
                if first in QUALIFIERS:
                    rtype = rtype.split(" ", 1)[1]
            note_types(rtype)
            lines.append(f"fn {name}({', '.join(out_params)}) -> {rtype}")

    methods = sorted({e.get("originalName") for e in docs("methods") if e.get("originalName")})
    for m in methods:
        lines.append(f"method {m}")
    for t in sorted(named_types):
        lines.append(f"type {t}")

    header = [
        "# Pine built-in catalog, GENERATED by tools/PineBuiltinCatalog/make_catalog.py - do not edit; corrections go",
        "# into builtins.manual.txt, whose entries replace the generated ones of the same name.",
        f"# Source: frizLabz-FFriZz/PineScript-v6-vscode Pine_Script_Documentation/pineDocs.json (MIT), SHA-256 "
        f"{hashlib.sha256(raw).hexdigest()}",
        "# Grammar: src/Pine/PineCompiler/Builtins/BuiltinCatalog.cs.",
    ]
    out.write_text("\n".join(header + lines) + "\n", encoding="utf-8", newline="\n")
    n_fn = sum(1 for l in lines if l.startswith("fn "))
    print(f"[CATALOG][END] lines={len(lines)} fn={n_fn} var={sum(1 for l in lines if l.startswith('var '))} "
          f"const={sum(1 for l in lines if l.startswith('const '))} method={len(methods)} type={len(named_types)} "
          f"skipped={len(skipped)} any_params={sum(l.count(': any') for l in lines if l.startswith('fn '))}")
    for s in skipped:
        print("  skipped " + s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
