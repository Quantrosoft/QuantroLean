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
"""config_calls.py --out calls.json --files files_all.csv[,...] --corpus folder[,...]: the constants other collected files give the required
fields of a program's config classes [OTHER-CALLS]

A strategy often comes without the values it runs with: `trade_size: Decimal` has no default, the call that sets it stands in the script
beside it. For every file of the corpus folders (<sha256>.py) that defines a class named *Config with fields without a default, this looks
through the calls of a class of that name (and the config dictionaries of ImportableStrategyConfig) in all the files and keeps, field by
field, the text of a constant: a call of the same repository first, then the call that sets most of the fields. Output: {sha256:
{class: {field: text}}}, read by run_nautilus.py --calls. files_all.csv (platform;repo;...;sha256;...) names the repositories."""
import argparse
import ast
import csv
import json
from collections import defaultdict
from pathlib import Path


def fields_asked(node: ast.ClassDef) -> list:
    return [b.target.id for b in node.body if isinstance(b, ast.AnnAssign) and b.value is None and isinstance(b.target, ast.Name)]


def constant(node) -> bool:
    """a literal, a list or dictionary of them, or a plain call of one (Decimal("1"))"""
    if isinstance(node, ast.Call):
        return isinstance(node.func, ast.Name) and node.func.id in ("Decimal", "int", "float", "str") and all(constant(a) for a in node.args) and not node.keywords
    if isinstance(node, ast.UnaryOp):
        return constant(node.operand)
    if isinstance(node, ast.BinOp):
        return constant(node.left) and constant(node.right)
    if isinstance(node, (ast.List, ast.Tuple)):
        return all(constant(e) for e in node.elts)
    if isinstance(node, ast.Dict):
        return all(k is not None and constant(k) for k in node.keys) and all(constant(v) for v in node.values)
    return isinstance(node, ast.Constant)


def calls(tree):
    """(class name, {field: text}) of every call in a file that sets a config's fields by name"""
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else ""
        if not name.endswith("Config"):
            continue
        given = {k.arg: k.value for k in n.keywords if k.arg}
        if isinstance(given.get("config_path"), ast.Constant) and isinstance(given.get("config"), ast.Dict):
            d = given["config"]
            name, given = str(given["config_path"].value).split(":")[-1], {k.value: v for k, v in zip(d.keys, d.values) if isinstance(k, ast.Constant)}
        found = {k: ast.unparse(v) for k, v in given.items() if constant(v)}
        if found:
            yield name, found


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split(":")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--files", required=True)
    ap.add_argument("--corpus", required=True)
    a = ap.parse_args()
    repo = {}
    for f in a.files.split(","):
        with open(f, encoding="utf-8-sig", newline="") as h:
            for r in csv.DictReader(h, delimiter=";"):
                repo.setdefault(r["sha256"], r["repo"])
    asked, given = {}, defaultdict(list)
    for folder in a.corpus.split(","):
        for p in sorted(Path(folder).glob("*.py")):
            try:
                tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
            except (SyntaxError, ValueError, RecursionError):
                continue
            want = {n.name: fields_asked(n) for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and "Config" in n.name}
            if any(want.values()):
                asked[p.stem] = {k: v for k, v in want.items() if v}
            for name, found in calls(tree):
                given[name].append((p.stem, found))
    out = {}
    for sha, classes in asked.items():
        for name, want in classes.items():
            best = sorted(given.get(name, ()), key=lambda c: (repo.get(c[0]) != repo.get(sha), -sum(w in c[1] for w in want), c[0]))
            values = {}
            for _, found in best:
                for w in want:
                    if w in found:
                        values.setdefault(w, found[w])
            if values:
                out.setdefault(sha, {})[name] = values
    Path(a.out).write_text(json.dumps(out, indent=0, sort_keys=True), encoding="utf-8")
    print(len(asked), "files ask for values,", len(out), "find some")


if __name__ == "__main__":
    main()
