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
"""Every Pine script of a corpus over many charts with tools/PineMatrix: one part of the corpus per call.

  python -I run_pine.py --inventory <inventory.csv> --corpus <folder with <sha256>.<ext>> --bars-dir <folder>
                        --charts NAS100_1h,NAS100_4h,... [--feeds NAS100_5m,...] --out <folder> [--part 1/6]
                        [--kinds bot,strategy-without-orders,other] [--names <list.txt>] [--tool <PineMatrix.exe>]
                        [-- <more PineMatrix options>]

--inventory is the table of the sorted files (platform;sha256;ext;kind;...), --names a list of sha256 instead of it. A
part takes every n-th script, so the parts are equally heavy; each writes <out>/p<k>.jsonl, .trades and .begun
(tools/PineMatrix/README.md). The tool ends itself with exit code 3 when scripts hang, and a script that ends the process
is named a crash after its second attempt: the part is started again until it ends with 0, at most --starts times. Exit
code 0 = every script of the part has its lines.

[SWITCHES] <out>/switches.txt names the PineMatrix switches of the runs (--once-per-bar, --magnify ...): a line of the
results describes what the script asks for, not what a switch changed after its declaration. A folder holds the runs of one
set of switches; another set ends the call."""
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_TOOL = Path(__file__).resolve().parent.parent / "PineMatrix" / "bin" / "Release" / "PineMatrix.exe"
IDLE = getattr(subprocess, "IDLE_PRIORITY_CLASS", 0)


def scripts(args) -> list[str]:
    corpus = Path(args.corpus)
    if args.names:
        names = [f"{n.strip()}.pine" for n in Path(args.names).read_text(encoding="utf-8").splitlines() if n.strip()]
    else:
        kinds = set(args.kinds.split(","))
        with open(args.inventory, encoding="utf-8", newline="") as f:
            names = sorted(f"{r['sha256']}.{r['ext']}" for r in csv.DictReader(f, delimiter=";")
                           if r["platform"] == "pine" and r["kind"] in kinds)
    k, n = (int(x) for x in args.part.split("/"))
    files = [corpus / name for name in names[k - 1::n]]
    missing = [f.name for f in files if not f.is_file()]
    if missing:
        raise SystemExit(f"{len(missing)} scripts of the list are not in {corpus}: {missing[:3]}")
    return [str(f) for f in files]


def main() -> int:
    own, more = sys.argv[1:], []
    if "--" in own:
        i = own.index("--")
        own, more = own[:i], own[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inventory")
    ap.add_argument("--names")
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--bars-dir", required=True)
    ap.add_argument("--charts", required=True)
    ap.add_argument("--feeds", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--kinds", default="bot,strategy-without-orders,other")
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--starts", type=int, default=40)
    args = ap.parse_args(own)
    if not args.names and not args.inventory:
        ap.error("--inventory or --names")
    out, part = Path(args.out), "p" + args.part.split("/")[0]
    out.mkdir(parents=True, exist_ok=True)
    switches, said = " ".join(sorted({w for w in more if w.startswith("--")})), out / "switches.txt"
    if said.exists() and said.read_text(encoding="utf-8").strip() != switches:
        sys.exit(f"[SWITCHES] {said} names other switches: {switches}")
    said.write_text(switches + "\n", encoding="utf-8")
    todo = out / f"{part}.txt"
    files = scripts(args)
    todo.write_text("".join(f + "\n" for f in files), encoding="utf-8")
    bars = Path(args.bars_dir)
    cmd = [args.tool, "--out", str(out), "--part", part]
    for option, names in (("--bars", args.charts), ("--feed", args.feeds)):
        for name in filter(None, names.split(",")):
            cmd += [option, str(bars / f"{name}.csv")]
    cmd += more + [str(todo)]
    print(f"{part}: {len(files)} scripts, {args.charts.count(',') + 1} charts", flush=True)
    for start in range(1, args.starts + 1):
        t0 = time.time()
        rc = subprocess.run(cmd, creationflags=IDLE).returncode
        print(f"{part}: start {start} ended with exit code {rc} after {time.time() - t0:.0f} s", flush=True)
        if rc in (0, 2):
            return rc
    return 1


if __name__ == "__main__":
    sys.exit(main())
