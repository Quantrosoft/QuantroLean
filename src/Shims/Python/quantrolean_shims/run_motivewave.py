# MIT License
#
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
"""Worker: one strategy (Java) written for the study interface of MotiveWave, run on the minutes of the shims.

  python -B run_motivewave.py --file X.java --run-dir out [--bars <folder>] [--data <folder>] [--markets NAS100,XAUUSD]
      [--timeframes 15m,1h,4h,1d] [--volume-bars <folder>] [--set name=value] [--trades] [--equity] [--time-limit 240]

The interface is that of the platform's public documentation (java/motivewave, own code); java/host has the market, the bars and the
orders, javarun.py compiles and starts the program. A strategy knows neither its market nor the size of its bars: every pair of
--markets and --timeframes is one run.

- The first bars (as many as the study asks for, 200 to 2000) are history; then the strategy is activated. Every bar is told when it
  has ended: first the study's calculate(), then what it signalled to onSignal(), then the strategy's onBarClose(). A study whose
  header asks for updates hears of every minute, one with an onTick() of its own of four prices a minute.
- A market order gets the next quote: the open of the next minute, or the price it was sent at inside a minute. A stop and a limit are
  filled at their price, or at the first price beyond where the market jumps over them; inside a minute the price goes to the nearer
  extreme first. Orders for the day end with the trading day.
- One position of one instrument. Bid, ask and last are one price; costs are not part of the result (fee 0).
- atr() is the plain mean of the true ranges and a line crosses another when it was at or beyond the other side one bar before: the
  documentation leaves both open.

[VOLUME-BARS] a program that reads volume runs on the markets of --volume-bars when that folder is given: the volume of a contract
for difference counts price changes, not contracts.

[FUTURE-NAMES] a program sees the micro future an index, gold or oil is traded with (MNQ, MES, MYM, MGC, MCL) and its point value: many ask for
the symbol before they do anything.

--data is a folder with bots/<sha256>.json {"path": path in the repository, "root": folder of the repository's Java files}.
Every trade_list row is scaled so that the middle fill is worth the deposit: entry, exit, units, entry price, exit price, gross, market,
side, fee, number."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims import javarun  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder, tf_seconds  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

SIZE = 10000.0
FUTURES = {"NAS100": "MNQ|2", "US500": "MES|5", "US30": "MYM|0.5", "XAUUSD": "MGC|10", "SPOTCRUDE": "MCL|100"}      # [FUTURE-NAMES]
VOLUME = r"\bgetVolume(?:AsFloat)?\s*\(|BarInput\.VOLUME|\brequiresVolume\s*=\s*true|\bgetVWAP\s*\(|VolumeProfile"


def result(r: dict, name: str, tf: str, t, close, args) -> dict:
    """one run as the other workers write it"""
    fills = np.array(r["fills"], float).reshape(-1, 3)
    out = {"class": name, "status": "ok", "symbol": r["market"], "timeframe": tf, "orders": len(fills), "deposit": SIZE}
    out |= {k: r[k] for k in ("bars", "history", "signals", "signal_list", "updates", "ticks", "errors", "first_error", "time_limit", "messages") if r.get(k)}
    if r.get("error") or r.get("errors") and not len(fills):
        return out | {"status": "error", "error": r.get("error") or r["first_error"], "trades": 0}
    units = SIZE / float(np.median(np.abs(fills[:, 1]) * fills[:, 2])) if len(fills) else 1.0
    rows, left = round_trips(r["market"], [(f[0] / 1000, f[1] * units, f[2]) for f in fills])
    out |= {"trades": len(rows), "net": round(sum(q[5] for q in rows), 6), "open_at_end": left}
    if len(fills):
        n = int(np.searchsorted(t, r["until"], "right"))
        k = np.searchsorted(fills[:, 0], t[:n], "right")
        held, cash = (np.concatenate([[0.0], np.cumsum(x)]) * units for x in (fills[:, 1], -fills[:, 1] * fills[:, 2]))
        e = SIZE + cash[k] + held[k] * close[:n]
        out["equity_dd"] = round(float(np.max(np.maximum.accumulate(np.maximum(e, SIZE)) - e)), 6)
        if args.equity:
            out["_equity"] = (pd.to_datetime(t[:n], unit="ms"), e)
    if args.trades:
        out["trade_list"] = rows
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--volume-bars", default=None)
    ap.add_argument("--data", default=None)
    ap.add_argument("--markets", default="NAS100,US500,XAUUSD,EURUSD,BTCUSD")
    ap.add_argument("--timeframes", default="15m,1h,4h,1d")
    ap.add_argument("--max-bars", type=int, default=3000000, help="minutes of each market")
    ap.add_argument("--time-limit", type=float, default=240.0)
    ap.add_argument("--set", action="append", default=[], help="a setting of the study: name=value")
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--signals", action="store_true", help="write what the study signalled: start of the bar, time, key, value, text")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--keep", action="store_true", help="leave the compiled program in the run folder")
    args = ap.parse_args()
    run_dir, file, t0 = Path(os.path.abspath(args.run_dir)), Path(os.path.abspath(args.file)), time.time()
    run_dir.mkdir(parents=True, exist_ok=True)
    known = Path(args.data or ".") / "bots" / f"{file.stem}.json"
    bot = json.loads(known.read_text(encoding="utf-8")) if args.data and known.exists() else {"path": file.name, "root": None}
    out = {"file": str(file), "status": "error", "path": bot["path"]}
    source, program = run_dir / "source", run_dir / "classes"
    for p in (source, program):
        shutil.rmtree(p, ignore_errors=True)
    classes = javarun.layer("motivewave")
    copy, name = javarun.stage(file, bot["path"], Path(args.data) / bot["root"] if bot["root"] else None, source, "com.motivewave.platform.sdk")
    said = "no class in the file" if copy is None else javarun.javac([copy], program, [source], [classes])
    if said:
        out.update(status="no_strategy" if copy is None else "error", error={"type": "compile", "msg": said.replace(str(source), "")[:3000]})
    else:
        used = {p.relative_to(program).with_suffix("").as_posix().split("$")[0] for p in program.rglob("*.class")}
        reads = [k for k in sorted(used) if (source / f"{k}.java").exists() and re.search(VOLUME, javarun.clean(javarun.read(source / f"{k}.java")))]
        bars, sizes = BarSource(Path(args.bars), args.markets.split(",")[0]), {}
        markets = args.markets.split(",")
        if reads and args.volume_bars:      # [VOLUME-BARS]
            bars = BarSource(Path(args.volume_bars), markets[0])
            markets = [m for m in markets if m in bars.available]
            out["volume_bars"] = reads
        for tf in args.timeframes.split(","):
            sizes["-1" if tf == "1d" else "-7" if tf == "1w" else str(tf_seconds(tf) * 1000)] = tf
        job, seen = {"job": "qljava.motivewave.Run", "class": name, "markets": ",".join(markets), "sizes": ",".join(sizes), "deposit": SIZE}, {}
        for m in markets:
            job[f"market.{m}"], *seen[m] = javarun.minutes(bars, m, run_dir / f"{m}.f64", args.max_bars)
            if m in FUTURES:
                job[f"symbol.{m}"] = FUTURES[m]
        job |= {f"set.{k}": v for k, _, v in (s.partition("=") for s in args.set)}
        if args.signals:
            job["signals"] = 1
        host = javarun.launch(job, run_dir, classes, program, args.time_limit)
        for p in run_dir.glob("*.f64"):
            p.unlink()
        results = [result(r, name.split(".")[-1], sizes[str(r["size"])], *seen[r["market"]], args) for r in host.get("results") or []]
        if results:
            out.update(results=results, status="ok" if any(r["status"] == "ok" for r in results) else "error")
            if out["status"] == "error":
                out["error"] = results[0]["error"]
        else:
            out["error"] = host.get("error") or "no result"
    if not args.keep:
        for p in (source, program, run_dir / "disk"):
            shutil.rmtree(p, ignore_errors=True)
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
