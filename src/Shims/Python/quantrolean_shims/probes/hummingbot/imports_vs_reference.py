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
"""Probe: every hummingbot module and name the scripts of a folder import - does it import on the original and on
the shim, and with the same result?

usage: python imports_vs_reference.py --ref <original build folder> --scripts <folder of .py scripts>
                                      [--shim <QuantroLean>/src/Shims/Python] [--out <folder>]

The original build folder holds `src` (hummingbot's source distribution with its Cython modules built in place) and
`site` (the libraries it installs). Each engine runs in its own child process (this file with --engine): the
original on src and site, the shim on the shim folder and the original's site, so both import the same libraries.
A module counts as "ok" or as the type of the exception its import raises; a name as "ok", "missing" (neither an
attribute nor a submodule) or "module fails". Prints every module and name whose result differs, and the count."""
from __future__ import annotations

import argparse
import ast
import collections
import importlib
import json
import logging
import os
import subprocess
import sys
from pathlib import Path


def collect(scripts: str) -> tuple[dict, dict]:
    """the hummingbot modules and module:name pairs the scripts import, with the number of files that do"""
    mods, names = collections.Counter(), collections.Counter()
    for p in sorted(Path(scripts).glob("*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        fm, fn = set(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "hummingbot":
                fm.add(node.module)
                fn.update(f"{node.module}:{a.name}" for a in node.names if a.name != "*")
            elif isinstance(node, ast.Import):
                fm.update(a.name for a in node.names if a.name.split(".")[0] == "hummingbot")
        mods.update(fm)
        names.update(fn)
    return dict(mods), dict(names)


def engine(paths: list[str], wanted: str, out: str):
    """child process: import every module and name of the wanted file, write the results"""
    for p in reversed(paths):
        sys.path.insert(0, p)
    logging.disable(logging.CRITICAL)
    w = json.loads(Path(wanted).read_text(encoding="utf-8"))
    res = {}
    for m in w["modules"]:
        try:
            importlib.import_module(m)
            res[m] = "ok"
        except BaseException as e:  # noqa: BLE001 - the import result is what is measured
            res[m] = type(e).__name__
    for mn in w["names"]:
        m, n = mn.split(":", 1)
        if res.get(m) != "ok":
            res[mn] = "module fails"
        elif hasattr(sys.modules[m], n):
            res[mn] = "ok"
        else:
            try:
                importlib.import_module(f"{m}.{n}")
                res[mn] = "ok"
            except BaseException:  # noqa: BLE001
                res[mn] = "missing"
    Path(out).write_text(json.dumps(res, indent=0), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--scripts")
    ap.add_argument("--shim", default=str(Path(__file__).resolve().parents[3]))
    ap.add_argument("--out", default="hb_imports_probe")
    ap.add_argument("--engine", nargs="*", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.engine:
        engine(a.engine[2:], a.engine[0], a.engine[1])
        return
    os.makedirs(a.out, exist_ok=True)
    mods, names = collect(a.scripts)
    wanted = os.path.join(a.out, "wanted.json")
    Path(wanted).write_text(json.dumps({"modules": mods, "names": names}, indent=0), encoding="utf-8")
    ref, site = os.path.join(a.ref, "src"), os.path.join(a.ref, "site")
    runs = {"reference": [ref, site], "shim": [a.shim, site]}
    results = {}
    for name, paths in runs.items():
        out = os.path.join(a.out, f"{name}.json")
        env = {k: v for k, v in os.environ.items() if not k.startswith("QL_HB_")}
        subprocess.run([sys.executable, "-I", __file__, "--ref", a.ref, "--engine", wanted, out, *paths],
                       env=env, check=True)
        results[name] = json.loads(Path(out).read_text(encoding="utf-8"))
    weight = {**mods, **names}
    diff = [(weight[k], k, v, results["shim"].get(k)) for k, v in results["reference"].items()
            if results["shim"].get(k) != v]
    for files, key, r, s in sorted(diff, key=lambda d: (-d[0], d[1])):
        print(f"{files:4d} {key}  reference: {r}  shim: {s}")
    print(f"{len(mods)} modules, {len(names)} names, {len(diff)} differences")


if __name__ == "__main__":
    main()
