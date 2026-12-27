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
"""Corpus worker for one file with OctoBot evaluators (octobot_names.py), in its own process.

  python -B run_octobot.py --file <evaluators.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                [--bars <folder>] [--markets BTCUSD,US500] [--timeframes 1d,4h,1h] [--libs <folder with tentacles/Evaluator/Util and config>]
                [--max-bars 100000] [--trades] [--equity] [--time-limit 1500] [--modules <folder>]

Every technical and real-time evaluator of the file is asked at the close of each bar of each market and time frame; its notes trade as octobot_names.py says.
An evaluator that never gives a note is named in "silent"."""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import io
import json
import os
import sys
import time
import warnings
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import indicator_packages, run_pybroker, sandbox  # noqa: E402
from quantrolean_shims import octobot_names as names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import Captured, add_repo_modules, flush_equity, install_missing_finder, preload, repo_modules, seed_draws, source_spec, utf8_output  # noqa: E402


def main():
    out = {"file": ARGS.file, "status": "error"}
    run_pybroker.ARGS = ARGS
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
    markets = [m for m in ARGS.markets.split(",") if m]
    source = BarSource(Path(ARGS.bars), markets[0])
    libs = [os.path.abspath(x) for x in ARGS.libs.split(",") if x]
    os.chdir(run_dir)
    import scipy.signal  # noqa: F401 - before the sandbox
    indicator_packages.install()
    names.CONFIG[0] = next((x + "/config" for x in libs if os.path.isdir(x + "/config")), None)
    settings = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in Path(names.CONFIG[0]).glob("*.json")} if names.CONFIG[0] else {}
    names.settings_of = lambda cls: next((dict(settings[c.__name__]) for c in cls.__mro__ if c.__name__ in settings), {})
    names.install(libs)
    preload(text, ("octobot_commons", "octobot_evaluators", "octobot_trading", "octobot_services", "octobot_tentacles_manager", "tentacles", "tulipy", "quantrolean_shims"))
    shown = {(m, tf): source.frame(m, tf).tail(ARGS.max_bars) for m in markets if m in source.available for tf in ARGS.timeframes.split(",")}
    modules = repo_modules(ARGS.modules, ARGS.file)
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 200_000)
    sys.stdin = io.StringIO("")
    t0, begin, results, silent = time.time(), spent(), [], {}
    try:
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore")
            seed_draws()
            spec = source_spec("evaluators_file", ARGS.file)
            mod = sys.modules["evaluators_file"] = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            found = [c for c in vars(mod).values() if inspect.isclass(c) and issubclass(c, names.ASKED) and c.__module__ == mod.__name__ and "ohlcv_callback" in dir(c)]
            out["evaluators"] = [c.__name__ for c in found]
            for (m, tf), f in shown.items():
                bars = {"time": pd.DatetimeIndex(f["date"]).as_unit("s").asi8.astype(float), **{k: f[n].to_numpy(float) for k, n in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume"))}}
                for c in found:
                    if c.__name__ in silent and "type" in silent[c.__name__]:
                        continue
                    if spent() - begin > ARGS.time_limit:
                        out["markets_left_out"] = True
                        break
                    t1 = time.time()
                    try:
                        said, last = names.notes(c, bars, tf, lambda: spent() - begin > ARGS.time_limit)
                    except Exception as e:  # noqa: BLE001 - every failure is a result
                        silent[c.__name__] = run_pybroker.describe_exc(e)
                        continue
                    if not any(x is not None for x in said):
                        silent.setdefault(c.__name__, {"msg": "no note"})
                        continue
                    r = names.trade(bars, said, last)
                    trades, rest = round_trips(m, [(int(bars["time"][i]), q, px, 0.0) for i, q, px in r["fills"]])
                    values = np.array(r["values"])
                    high = np.maximum.accumulate(np.maximum(values, 10000.0))
                    q = {"class": c.__name__, "status": "ok", "kind": "bars", "symbol": m, "timeframe": tf, "deposit": 10000.0, "trades": len(trades), "orders": len(r["fills"]), "net": round(sum(x[5] for x in trades), 6), "bars": last,
                         "open_at_end": {m: round(rest, 8)} if abs(rest) > 1e-9 else {}, "equity_dd": round(float(np.max(high - np.minimum(values, r["worst"]))), 6) if len(values) else 0.0, "seconds": round(time.time() - t1, 2)}
                    if r["adds"]:
                        q["adds"] = int(r["adds"])
                    if last < len(f):
                        q["cut"] = True
                    if ARGS.trades:
                        q["trade_list"] = trades
                    if ARGS.equity:
                        q["_equity"] = (pd.DatetimeIndex(f["date"])[:last], values)
                    results.append(q)
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        out["error"] = out["main_error"] = run_pybroker.describe_exc(e)
    out["placeholder_modules"] = finder.used
    if silent:
        out["silent"] = silent
    if results:
        out["results"], out["status"] = results, "ok"
    elif "error" not in out:
        out["status"] = "no_strategy"
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    sandbox.suspend()
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default="BTCUSD")
    ap.add_argument("--timeframes", default="1d,4h,1h")
    ap.add_argument("--max-bars", type=int, default=100000)
    ap.add_argument("--time-limit", type=float, default=1500.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default="")
    ap.add_argument("--libs", default="")
    ap.add_argument("--data", default="")
    ARGS = ap.parse_args()
    main()
