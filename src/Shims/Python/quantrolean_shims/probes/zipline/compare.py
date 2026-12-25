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
"""Run the probes specNN.py on the original zipline and on the QuantroLean shim and diff their outputs.

    python compare.py --ref <site folder of the original zipline> --ref-python <python of that site>
                      --shim <folder that holds the shim package, i.e. src/Shims/Python>
                      [--same-python] [--out <folder for the .out and .diff files>] [spec numbers ...]

The original (zipline-reloaded 3.2.1) runs on its own interpreter (on Windows Python 3.11: bcolz-zipline has no
newer wheel), the shim on this one - or, with --same-python, on the reference's interpreter with the reference's site
after the shim (env QL_ZIP_SITE, [ZIP-SITE]), so that both runs share pandas and numpy. Each probe gets the folder as
argv[1] and a fresh work folder as argv[2] (ZIPLINE_ROOT and bundles live there). Masked before the diff: UUID hex order ids, object addresses, the work folder,
warnings with their source line. Exit code 0 when every probe is SAME."""
import argparse
import difflib
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MASKS = [(re.compile(r"\b[0-9a-f]{32}\b"), "<id>"),
         (re.compile(r"0x[0-9a-fA-F]+"), "0x<addr>"),
         (re.compile(r"on or before \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{6}\+00:00"), "on or before <now>")]


NUMEXPR_RX = re.compile(r"Error\.\s+nthreads cannot be larger than environment variable \"NUMEXPR_MAX_THREADS\" "
                        r"\(\d+\)")


def clean(text: str, work: str) -> list:
    out = []
    skip_source = False
    text = NUMEXPR_RX.sub("", text.replace("\r\n", "\n")).rstrip("\n")   # numexpr's note, printed without a newline
    for line in text.split("\n"):
        if "Warning" in line and ("Pandas" in line or "Deprecat" in line or "FutureWarning" in line
                                  or "RuntimeWarning" in line or "UserWarning" in line):
            skip_source = True   # the warning's source line follows, indented
            continue
        if skip_source and line.startswith("  "):
            skip_source = False
            continue
        skip_source = False
        line = line.replace(work, "<work>").replace(work.replace("\\", "/"), "<work>")
        for rx, rep in MASKS:
            line = rx.sub(rep, line)
        out.append(line)
    return out


def run(python: str, probe: str, site: str, out_path: str, extra_site: str = "") -> list:
    work = tempfile.mkdtemp(prefix="zipline_probe_")
    env = {**os.environ, "NUMEXPR_MAX_THREADS": "1", "NUMEXPR_NUM_THREADS": "1"}
    env.pop("QL_ZIP_SITE", None)
    if extra_site:
        env["QL_ZIP_SITE"] = extra_site   # [ZIP-SITE] the probe puts it on sys.path after the shim
    try:
        p = subprocess.run([python, "-I", "-X", "utf8", "-u", probe, site, work], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=900, cwd=HERE, env=env)
        text = p.stdout + p.stderr
        if p.returncode:   # a process that dies without a traceback (the original on can_trade("AAA")) shows here
            text += "\n[exit code %d]\n" % p.returncode
    finally:
        shutil.rmtree(work, ignore_errors=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return clean(text, work)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", required=True)
    ap.add_argument("--ref-python", required=True)
    ap.add_argument("--shim", required=True)
    ap.add_argument("--same-python", action="store_true",
                    help="run the shim on --ref-python too, with the reference's site after the shim [ZIP-SITE]")
    ap.add_argument("--out", default=None)
    ap.add_argument("specs", nargs="*")
    a = ap.parse_args()
    a.ref, a.shim = os.path.abspath(a.ref), os.path.abspath(a.shim)     # the probes run in another folder
    if not os.path.isfile(os.path.join(a.shim, "zipline", "__init__.py")):
        raise SystemExit(f"no zipline package in {a.shim}: with --same-python the original would run twice")
    out_dir = a.out or tempfile.mkdtemp(prefix="zipline_probes_")
    os.makedirs(out_dir, exist_ok=True)
    probes = sorted(glob.glob(os.path.join(HERE, "spec[0-9][0-9].py")))
    if a.specs:
        want = {int(s) for s in a.specs}
        probes = [p for p in probes if int(os.path.basename(p)[4:6]) in want]
    all_same = True
    for probe in probes:
        name = os.path.basename(probe)[:-3]
        ref = run(a.ref_python, probe, a.ref, os.path.join(out_dir, f"{name}_ref.out"))
        shim = run(a.ref_python if a.same_python else sys.executable, probe, a.shim,
                   os.path.join(out_dir, f"{name}_shim.out"), a.ref if a.same_python else "")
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
