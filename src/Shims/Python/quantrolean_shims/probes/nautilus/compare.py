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
"""Run the probes specNN.py on the original nautilus_trader and on the QuantroLean shim and diff their outputs.

    python compare.py --ref <folder that holds the original nautilus_trader package>
                      --shim <folder that holds the shim package, i.e. src/Shims/Python>
                      [--out <folder for the .out and .diff files>] [spec numbers ...]

Each probe gets the folder as argv[1] and puts it first on sys.path. Masked before the diff: UUIDs, trade-id hex,
wall-clock order-id stamps, object addresses, pandas deprecation warnings with their source line (the original's
own pandas calls raise some), and "cyfunction" (how a compiled function prints). Exit code 0 when every probe is
SAME."""
import argparse
import difflib
import glob
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MASKS = [(re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"), "<uuid>"),
         (re.compile(r"T-[0-9a-f]{16}-"), "T-<hex>-"),
         (re.compile(r"O-\d{8}-\d{6}-"), "O-<stamp>-"),
         (re.compile(r"0x[0-9a-fA-F]+"), "0x<addr>")]


def clean(text: str) -> list:
    out = []
    skip_source = False
    for line in text.replace("\r\n", "\n").split("\n"):
        if "Warning" in line and ("Pandas" in line or "Deprecat" in line or "FutureWarning" in line):
            skip_source = True   # the warning's source line follows, indented
            continue
        if skip_source and line.startswith("  "):
            skip_source = False
            continue
        skip_source = False
        if line.strip() in ("engine.run()",) or line.startswith("  engine.run"):
            continue
        line = line.replace("<cyfunction ", "<function ")   # a compiled function prints as cyfunction
        for rx, rep in MASKS:
            line = rx.sub(rep, line)
        out.append(line)
    return out


def run(probe: str, site: str, out_path: str) -> list:
    p = subprocess.run([sys.executable, "-I", "-X", "utf8", "-u", probe, site], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600, cwd=HERE)
    text = p.stdout + p.stderr
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return clean(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", required=True)
    ap.add_argument("--shim", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("specs", nargs="*")
    a = ap.parse_args()
    out_dir = a.out or tempfile.mkdtemp(prefix="nautilus_probes_")
    os.makedirs(out_dir, exist_ok=True)
    probes = sorted(glob.glob(os.path.join(HERE, "spec[0-9][0-9].py")))
    if a.specs:
        want = {int(s) for s in a.specs}
        probes = [p for p in probes if int(os.path.basename(p)[4:6]) in want]
    all_same = True
    for probe in probes:
        name = os.path.basename(probe)[:-3]
        ref = run(probe, a.ref, os.path.join(out_dir, f"{name}_ref.out"))
        shim = run(probe, a.shim, os.path.join(out_dir, f"{name}_shim.out"))
        diff = list(difflib.unified_diff(ref, shim, "ref", "shim", lineterm="", n=0))
        with open(os.path.join(out_dir, f"{name}.diff"), "w", encoding="utf-8") as f:
            f.write("\n".join(diff))
        if diff:
            all_same = False
            print(f"{name}: {sum(1 for d in diff if d[:1] in '+-') - 2} diff lines (ref {len(ref)} lines)", flush=True)
        else:
            print(f"{name}: SAME (ref {len(ref)} lines)", flush=True)
    print(f"outputs in {out_dir}")
    return 0 if all_same else 1


if __name__ == "__main__":
    sys.exit(main())
