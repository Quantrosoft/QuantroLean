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
"""Probe: hummingbot scripts run through the corpus worker on the original and on the shim, results compared.

usage: python corpus_vs_reference.py run --ref <original build folder> --scripts <folder of .py scripts>
                                         [--modules <folder>] [--days 7] [--out <folder>] [--jobs 2] [name ...]
       python corpus_vs_reference.py compare <reference runs folder> <shim runs folder>

run: quantrolean_shims/run_hummingbot.py runs each script (all of the folder, or the ones whose file name starts
with a given name) twice on the same bars - with QL_HB_REFERENCE set to the original build folder (its `src` and
`site`), and on the shim with the original's `site` as its libraries (--libs), so the two differ in hummingbot only.
compare: two folders of such runs (one sub-folder per script with its result.json, as run writes them and the
corpus runner does) are compared script by script.

Compared per script: the run's status, and per strategy class status, stage, fills, trades, net, end value, equity
drawdown, the error (type and message), the number of tick and async errors and the kinds of tick errors with the
place they lie (the engine's own code counts as one place, "engine", on both sides), and the trade list; an import
error is compared without the file path at its end ([IMPORT-PATH]).

[NETWORK-TRIES] A data feed of the original that connects to an exchange (the Binance liquidations stream, an OKX
feed) tries the network on every retry and logs the refusal (the worker's sandbox blocks sockets); the shim's feeds
are offline and log nothing. How many retries fall into a run depends on how long each refused name lookup takes on
the machine, so their count is not reproducible: a script whose results are equal once the reference's connection
errors that the shim lacks are left out is listed as "equal apart from the original's network tries".

The original reference build is a Windows build when this machine's C long has 32 bits: the shim then runs with
QL_HB_LONG32=1 (limit_order.py [HB-WIN-LONG32]) so that both truncate the order timestamps the same way."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WORKER = Path(__file__).resolve().parents[2] / "run_hummingbot.py"
FIELDS = ("status", "stage", "fills", "trades", "net", "end_value", "equity_dd", "tick_errors", "async_errors",
          "trade_list")
NETWORK = ("ClientConnector", "ClientOSError", "Cannot connect to host")
# [IMPORT-PATH] an import error names the file of the module it looked in: the original's build folder on one side,
# the snapshot on the other; the module name before it is compared
IMPORT_PATH = re.compile(r" \([^()]*[\\/][^()]*\.py\)$")


def message(e: dict) -> str:
    msg = str(e.get("msg"))
    if e.get("type") in ("ImportError", "ModuleNotFoundError"):
        msg = IMPORT_PATH.sub("", msg)
    return msg[:160]


def summary(path: Path) -> dict:
    if not path.is_file():
        return {"status": "no result"}
    r = json.loads(path.read_text(encoding="utf-8"))
    s = {"status": r.get("status"), "classes": [x.get("class") for x in r.get("results") or []]}
    for i, x in enumerate(r.get("results") or []):
        c = {f: x.get(f) for f in FIELDS}
        e = x.get("error") or {}
        c["error"] = [e.get("type"), message(e)] if e else None
        c["tick_error_kinds"] = {k.replace("@reference", "@engine").replace("@shim", "@engine"): v
                                 for k, v in (x.get("tick_error_kinds") or {}).items()}
        s[f"class{i}"] = c
    if not r.get("results") and r.get("error"):
        e = r["error"]
        s["error"] = [e.get("type"), message(e)]
    return s


def compare(ref_dir: str, shim_dir: str) -> int:
    names = sorted(set(os.listdir(ref_dir)) | set(os.listdir(shim_dir)))
    names = [n for n in names if os.path.isdir(os.path.join(ref_dir, n)) or os.path.isdir(os.path.join(shim_dir, n))]
    same = network = 0
    for n in names:
        r, s = summary(Path(ref_dir, n, "result.json")), summary(Path(shim_dir, n, "result.json"))
        if r == s:
            same += 1
            continue
        if without_network_tries(r, s) == s:
            network += 1
            print(f"== {n} equal apart from the original's network tries")
            continue
        print(f"== {n} differs")
        print("   reference:", json.dumps(r, default=str)[:1500])
        print("   shim     :", json.dumps(s, default=str)[:1500])
    print(f"{same} of {len(names)} scripts equal, {network} equal apart from the original's network tries")
    return len(names) - same - network


def without_network_tries(ref: dict, shim: dict) -> dict:
    """the reference summary without its connection-error kinds the shim's summary lacks ([NETWORK-TRIES])"""
    out = json.loads(json.dumps(ref))
    for key, c in out.items():
        if not key.startswith("class") or not isinstance(c, dict):
            continue
        theirs = (shim.get(key) or {}).get("tick_error_kinds") or {}
        for kind in [k for k in c.get("tick_error_kinds") or {} if k not in theirs and any(w in k for w in NETWORK)]:
            c["tick_errors"] = (c.get("tick_errors") or 0) - c["tick_error_kinds"].pop(kind)
    return out


def run_one(a, script: Path, engine: str) -> int:
    rd = Path(a.out, engine, script.stem)
    rd.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("QL_HB_")}
    cmd = [sys.executable, "-I", str(WORKER), "--file", str(script), "--run-dir", str(rd), "--days", str(a.days),
           "--trades"]
    if a.modules:
        cmd += ["--modules", a.modules]
    if engine == "reference":
        env["QL_HB_REFERENCE"] = a.ref
    else:
        cmd += ["--libs", os.path.join(a.ref, "site")]
        if ctypes.sizeof(ctypes.c_long) == 4:
            env["QL_HB_LONG32"] = "1"
    return subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("run")
    r.add_argument("--ref", required=True)
    r.add_argument("--scripts", required=True)
    r.add_argument("--modules")
    r.add_argument("--days", type=int, default=7)
    r.add_argument("--out", default="hb_corpus_probe")
    r.add_argument("--jobs", type=int, default=2)
    r.add_argument("names", nargs="*")
    c = sub.add_parser("compare")
    c.add_argument("ref_runs")
    c.add_argument("shim_runs")
    a = ap.parse_args()
    if a.mode == "compare":
        sys.exit(1 if compare(a.ref_runs, a.shim_runs) else 0)
    scripts = sorted(p for p in Path(a.scripts).glob("*.py") if not a.names or any(p.name.startswith(n) for n in a.names))
    jobs = [(s, e) for s in scripts for e in ("reference", "shim")]
    with ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(lambda j: run_one(a, *j), jobs))
    sys.exit(1 if compare(os.path.join(a.out, "reference"), os.path.join(a.out, "shim")) else 0)


if __name__ == "__main__":
    main()
