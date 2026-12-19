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
"""[REAL-NAMES] Write the table of the original nautilus_trader's modules and public names that the corpus runner holds
a strategy's imports against (run_nautilus.py, runner_common MissingFinder):

    python real_names.py --ref <folder that holds the original nautilus_trader package> --out <json>

Every module of the package (tests left out) is imported under the corpus runs' policy - a library's import of a
live-trading client fails as in a corpus run (runner_common LiveClientFinder) - and recorded as {"package": <true for
a package>, "names": <the sorted public names, dir() without a leading underscore>}, or, when the import fails, as
{"error": <exception type>, "msg": <the message without a trailing file path in parentheses>}. A package whose import
fails is not walked; its submodules fail with it. A black box: modules are imported and listed, never read. One
module per line after a first line {"version": ...}."""
import argparse
import importlib
import importlib.util
import json
import os
import pkgutil
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = os.path.join(os.path.dirname(os.path.dirname(HERE)), "runner_common.py")
PATH_TAIL = re.compile(r" \((?:[A-Za-z]:|/|unknown location)[^()]*\)$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("ql_runner_common", COMMON)
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    common.install_missing_finder(os.path.join(HERE, "no_strategy.py"))   # the corpus policy, no strategy file
    sys.path.insert(0, os.path.abspath(a.ref))
    import nautilus_trader
    def public(m):
        return sorted(n for n in dir(m) if not n.startswith("_"))

    table = {"nautilus_trader": {"package": True, "names": public(nautilus_trader)}}
    for info in pkgutil.walk_packages(nautilus_trader.__path__, "nautilus_trader.", onerror=lambda n: None):
        name = info.name
        if any(p in ("test", "tests", "test_kit") for p in name.split(".")):
            continue
        try:
            m = importlib.import_module(name)
            table[name] = {"package": hasattr(m, "__path__"), "names": public(m)}
        except Exception as e:  # the table records how the original fails
            table[name] = {"error": type(e).__name__, "msg": PATH_TAIL.sub("", str(e))}
    version = getattr(nautilus_trader, "__version__", "")
    lines = [json.dumps({"version": version}, ensure_ascii=False)]
    lines += [json.dumps({k: table[k]}, ensure_ascii=False) for k in sorted(table)]
    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, a.out)
    bad = {k: v for k, v in table.items() if "error" in v}
    print(f"nautilus_trader {version}: {len(table)} modules, {len(bad)} fail to import, "
          f"{sum(len(v.get('names', ())) for v in table.values())} names -> {a.out}")
    for k, v in sorted(bad.items()):
        print(f"  {k}: {v['error']}: {v['msg'][:150]}")


if __name__ == "__main__":
    main()
