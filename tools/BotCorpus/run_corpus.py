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
"""Run a shim worker over every bot of one platform of the corpus, one process per bot, N at a time.

The worker (for freqtrade src/Shims/Python/quantrolean_shims/run_freqtrade.py) takes `--file <source> --run-dir
<empty folder>` and writes <run-dir>/result.json; each bot runs in its own process so a strategy cannot leave state
behind for the next one. A worker that uses more than --timeout seconds of processor time (active_run.py
[ACTIVE-TIMEOUT]) is killed with the processes it started and recorded as stage "timeout"; one that
reserves more than --memory-gb (24) as stage "memory" [MEMORY-LIMIT]; one that writes more than --write-gb (20) to files as
stage "written" [WRITE-LIMIT]; one that exits without a result as stage "crash"
with the tail of its stderr. Processes start at idle priority, in Python's UTF-8
mode (-X utf8).

    python -I run_corpus.py --inventory <inventory.csv> --platform freqtrade --corpus <dir with <sha256>.<ext>>
                            --worker <worker.py> --out <dir> [--workers 8] [--timeout 600] [--limit N] [--resume]
                            [--no-modules-fallback] [--scratch <folder>] [-- <extra worker args>]

With `--reparse` among the worker args (a worker that can re-evaluate a finished run, such as run_lean.py) every bot
that has a result.json is handed to the worker with it kept, the others are skipped.

With `--modules <dir>` among the worker args a bot runs with its repository's own modules. When that run fails and
the bot's modules were loaded (result `repo_modules` true), the bot runs once more without them (the modules become
placeholders, as without --modules): a repository module often pulls in packages the run does not have (plotting
servers, data vendors, databases) or writes outside the run folder on import. The second result is kept when it is
ok, with `modules_fallback` holding the first error; otherwise the first result stays. --no-modules-fallback turns
this off.

[ONE-CORE] A worker's matrix libraries (OpenMP, OpenBLAS, MKL, numexpr, numba) use one thread, unless the environment says otherwise: with the default
one program of a pool of eight took twenty cores.

With `--scratch <folder>` a bot runs in a folder of its own there and is brought to <out> when it has ended, result.json last
[SCRATCH]: many programs rewrite a small file at every bar, which on a slow disk holds up everything else that uses it. What a
program wrote to places outside its run folder (`_disk`, `sandbox_fs`) stays behind.

Output: <out>/<sha256[:12]>/result.json per bot, <out>/progress.log, <out>/done.txt at the end."""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import active_run  # noqa: E402  [ACTIVE-TIMEOUT]

IDLE = 0x00000040 if os.name == "nt" else 0
LEFT_BEHIND = {"_disk", "sandbox_fs"}


def bots(inventory: Path, platform: str):
    with open(inventory, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if r["platform"] == platform and r["kind"] == "bot":
                yield r


def bring(rd: Path, home: Path) -> None:
    """[SCRATCH] a finished run to its place; result.json comes last, so a folder that has one is whole"""
    if home.exists():
        shutil.rmtree(home)
    shutil.copytree(rd, home, ignore=lambda at, names: {n for n in names if n in LEFT_BEHIND or n == "result.json" and Path(at) == rd})
    shutil.copyfile(rd / "result.json", home / "result.part")
    os.replace(home / "result.part", home / "result.json")
    shutil.rmtree(rd, ignore_errors=True)


def run_one(args, row, extra) -> dict:
    home = Path(args.out) / row["sha256"][:12]
    reparse, done = "--reparse" in extra, (home / "result.json").exists()
    if (args.resume and done and not reparse) or (reparse and not done):
        return {"status": "skipped"}
    if not args.scratch or reparse:
        return in_folder(args, row, extra, home)
    out = Path(args.out).resolve()
    rd = Path(args.scratch) / f"{out.name}_{zlib.crc32(str(out).lower().encode()):08x}" / home.name
    shutil.rmtree(rd, ignore_errors=True)      # of a pool that was ended
    result = in_folder(args, row, extra, rd)
    bring(rd, home)
    return result


def in_folder(args, row, extra, rd: Path) -> dict:
    """one bot in run folder rd, once more without its repository modules where that may help"""
    src = Path(args.corpus) / f"{row['sha256']}.{row['ext']}"
    res = rd / "result.json"
    reparse = "--reparse" in extra
    rd.mkdir(parents=True, exist_ok=True)
    if res.exists() and not reparse:
        res.unlink()
    # -X utf8: files the strategy opens without an encoding are UTF-8, as on the Linux and macOS machines most of
    # the corpus was written on (Windows' default code page cannot write most non-Latin text)
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", args.worker, "--file", str(src), "--run-dir", str(rd), *extra]
    t0 = time.time()
    stage, tail = None, ""
    try:
        p = active_run.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=args.timeout, creationflags=IDLE, memory_gb=args.memory_gb, write_gb=args.write_gb)
        if not res.exists():
            stage, tail = "crash", (p.stderr or p.stdout or "")[-2000:]
    except subprocess.TimeoutExpired as e:
        stage = "memory" if isinstance(e, active_run.OverMemory) else "written" if isinstance(e, active_run.OverWritten) else "timeout"
    if stage and not reparse:
        res.write_text(json.dumps({"file": str(src), "status": "error", "stage": stage,
                                   "error": {"type": stage, "msg": tail[-400:], "module": "", "where": "",
                                             "inner": "", "strategy_line": "", "tb": tail},
                                   "seconds": round(time.time() - t0, 2)}), encoding="utf-8")
    try:
        out = json.loads(res.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "error"}
    if (out.get("status") == "error" and out.get("repo_modules") is True and "--modules" in extra
            and args.modules_fallback and not reparse):
        out = modules_fallback(args, row, extra, out, rd)
    return out


def without_modules(extra: list[str]) -> list[str]:
    """the worker args without `--modules <dir>`"""
    out, skip = [], False
    for x in extra:
        if skip:
            skip = False
        elif x == "--modules":
            skip = True
        elif not x.startswith("--modules="):
            out.append(x)
    return out


def modules_fallback(args, row, extra, first: dict, rd: Path) -> dict:
    """runs the bot again without its repository modules; keeps that result when it is ok"""
    res = rd / "result.json"
    keep = rd / "result_modules.json"
    res.replace(keep)
    second = in_folder(args, row, without_modules(extra), rd)
    if second.get("status") == "ok":
        err = first.get("main_error") or first.get("error") or {}
        second["modules_fallback"] = {"type": err.get("type"), "msg": str(err.get("msg", ""))[:300],
                                      "stage": first.get("stage")}
        res.write_text(json.dumps(second), encoding="utf-8")
        keep.unlink()
        return second
    keep.replace(res)
    return first


def main():
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "NUMBA_NUM_THREADS"):       # [ONE-CORE]
        os.environ.setdefault(name, "1")
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--platform", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--worker", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--memory-gb", type=float, default=24)  # of one worker and what it started; 0: no limit
    ap.add_argument("--write-gb", type=float, default=20)  # to files, all together; 0: no limit
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--scratch", default="")
    ap.add_argument("--no-modules-fallback", dest="modules_fallback", action="store_false")
    args, extra = ap.parse_known_args()
    extra = [x for x in extra if x != "--"]
    Path(args.out).mkdir(parents=True, exist_ok=True)
    rows = list(bots(Path(args.inventory), args.platform))
    if args.limit:
        rows = rows[:args.limit]
    log = open(Path(args.out) / "progress.log", "a", encoding="utf-8")
    lock = threading.Lock()
    counts = {"ok": 0, "error": 0, "skipped": 0, "other": 0}
    t0 = time.time()
    print(f"{time.strftime('%d.%m.%Y %H:%M:%S')} {args.platform}: {len(rows)} bots, {args.workers} workers",
          file=log, flush=True)

    def job(row):
        r = run_one(args, row, extra)
        st = r.get("status", "other")
        with lock:
            counts[st if st in counts else "other"] += 1
            n = sum(counts.values())
            if n % 100 == 0 or n == len(rows):
                el = time.time() - t0
                print(f"{time.strftime('%d.%m.%Y %H:%M:%S')} {n}/{len(rows)} {counts} {el / 60:.1f} min",
                      file=log, flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(job, rows))
    (Path(args.out) / "done.txt").write_text(json.dumps(counts), encoding="utf-8")
    log.close()


if __name__ == "__main__":
    main()
