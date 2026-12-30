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
"""List what a newer Pine v6 reference has and the built-in catalog lacks: functions, parameters, constants,
parameter types the catalog does not cover, and parameters that take a wider qualifier there (`input bool` where the
catalog wants `const bool`). A finding is a candidate for builtins.manual.txt, not an entry: the version
it exists in (v5 and v6, or v6 only) comes from TradingView's release notes or a corpus script, and every manual entry
names its evidence.

The reference read here is the Pine v6 reference as data of the MIT-licensed VS Code extension folknor/pinescript-vscode-extension
("pine-tools", scraped from TradingView's reference manual): `pine-data/raw/v6/complete-v6-details.json` (functions with
their parameters and types) and `pine-data/raw/v6/v6-language-constructs.json` (constants by namespace). It lists one
signature per function (overloads merged) and marks every parameter optional, so neither the overloads nor optionality
are compared. Variadic placeholders (`arg1`), generic spellings (`array.new<type>`) and parameters the scrape could not
type (`ticker.kagi`: `unknown`) show up as findings and are ignored by the reader.

    python -I compare_reference.py <complete-v6-details.json> <v6-language-constructs.json> <builtins.generated.txt> <builtins.manual.txt>
"""
from __future__ import annotations

import json
import re
import sys


def catalog_entries(paths: list[str]):
    """Parameter names and types per function, and the names of variables and constants, of the catalog files."""
    params: dict[str, dict[str, set[str]]] = {}
    names: set[str] = set()
    for path in paths:
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            m = re.match(r"fn(?:@\d+)? ([\w.]+)(?:<[^>]*>)?\((.*)\)\s*->", line)
            if m:
                fn = params.setdefault(m.group(1), {})
                for p in re.split(r",\s*(?![^<\[]*[>\]])", m.group(2)):
                    pm = re.match(r"(?:\.\.\.)?(\w+)\??\s*:\s*(.+)", p.strip())
                    if pm:
                        fn.setdefault(pm.group(1), set()).add(pm.group(2))
                continue
            m = re.match(r"(?:param@\d+\+?|retype(?:@\d+\+?)?|dynamic) ([\w.]+)\.(\w+)(?:@\d+)?\s*:\s*(.+)", line)
            if m:
                params.setdefault(m.group(1), {}).setdefault(m.group(2), set()).add(m.group(3))
                continue
            m = re.match(r"optional ([\w.]+)\.(\w+)", line)
            if m:
                params.setdefault(m.group(1), {}).setdefault(m.group(2), set())
                continue
            m = re.match(r"(?:var|const) ([\w.]+)", line)
            if m:
                names.add(m.group(1))
    return params, names


def base_types(spelling: str) -> set[str]:
    """The type names of a spelling without its qualifier: `series int/string` -> {int, string}."""
    t = re.sub(r"^(const|input|simple|series)\s+", "", spelling.strip())
    return {x.strip() for x in re.split(r"[|/]", t)}


QUALIFIERS = ("const", "input", "simple", "series")  # each one also takes what the ones before it take


def qualifier_rank(spelling: str) -> int | None:
    """Position of a spelling's qualifier in QUALIFIERS, None when it names none."""
    word = spelling.strip().split(" ", 1)[0]
    return QUALIFIERS.index(word) if word in QUALIFIERS else None


def main() -> int:
    if len(sys.argv) < 5:
        print(__doc__)
        return 2
    functions = json.load(open(sys.argv[1], encoding="utf-8"))["functions"]
    constants = json.load(open(sys.argv[2], encoding="utf-8"))["constants"]["byNamespace"]
    params, names = catalog_entries(sys.argv[3:])

    missing_functions, findings = [], 0
    for key in sorted(functions):
        f = functions[key]
        name = f["name"].rstrip("()")
        if name not in params:
            missing_functions.append(name)
            continue
        ours = params[name]
        for p in f.get("parameters", []):
            if p["name"] not in ours:
                print(f"parameter  {name}.{p['name']}: {p['type']}")
                findings += 1
                continue
            spelling = p["type"]
            if spelling == "unknown" or "<" in spelling or len(spelling) > 40 or not ours[p["name"]]:
                continue
            wanted = qualifier_rank(spelling)
            taken = [r for r in map(qualifier_rank, ours[p["name"]]) if r is not None]
            if wanted is not None and taken and wanted > max(taken):
                print(f"qualifier  {name}.{p['name']}: reference {spelling}, catalog {' / '.join(sorted(ours[p['name']]))}")
                findings += 1
            mine = set().union(*(base_types(t) for t in ours[p["name"]]))
            if "any" in mine or any(t in ("T", "K", "V") or "<" in t for t in mine):
                continue
            if base_types(spelling) - mine:
                print(f"type       {name}.{p['name']}: reference {spelling}, catalog {' / '.join(sorted(ours[p['name']]))}")
                findings += 1
    for name in missing_functions:
        print(f"function   {name}")
        findings += 1
    for namespace, members in sorted(constants.items()):
        for member in members if isinstance(members, list) else []:
            if f"{namespace}.{member}" not in names:
                print(f"constant   {namespace}.{member}")
                findings += 1
    print(f"[COMPARE][END] findings={findings}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
