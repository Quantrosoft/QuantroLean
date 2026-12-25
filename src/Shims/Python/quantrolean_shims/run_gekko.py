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
"""Worker: one trading method written for Gekko, the JavaScript bot for coins (MIT), run in Node on the bars of the shims.

  python -B run_gekko.py --file strategies/X.js --run-dir out [--bars <folder>] [--data <folder>] [--markets BTCUSD,XAUUSD]
      [--timeframes 15m,1h,4h,1d] [--trades] [--equity] [--time-limit 120]

The interface is that of Gekko's public documentation; js/gekko.js holds it, js/host.js runs the file in a context of its own
without disk, network or processes, js/ta.js the indicators under their TA-Lib and Tulip names. Node must be installed.

A method knows neither its market nor its candle size, both are in the user's configuration: every pair of --markets and
--timeframes is one run of it. The advice trades at the close of the candle it was given on, as Gekko's paper trader does.
Each run is told twice:

- "spot": 'long' buys, 'short' sells what is held and the account is flat, which is all Gekko can do
- "both sides" [BOTH-SIDES]: the same advice, with a sale of the same size while it says 'short' - what the rule says about a
  falling market. Not run for a method with a trailing stop, whose sale is none of its advice

[PLATFORM-INDICATORS] addIndicator() takes the repository's own file of that name. Collections mix methods of Gekko's older and
newer versions with one set of indicators; a method that gives no advice with those runs once more with the platform's
("indicators": "platform").

[OWN-SETTINGS] the values a method reads: the .toml of its name in its repository, else its section of the repository's
sample-config.js, else Gekko's own sample values for a method of that name, else a number by the setting's name (listed in
"asked"). --data is a folder with bots/<sha256>.json {"path", "files": {repository path: blob}} and blobs/<xx>/<blob>: the
modules, .toml files and the configuration that lie beside the method in its repository.

Costs are not part of the result: fee 0 in every row of trade_list."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims.bars import BarSource, default_folder, tf_seconds  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

SIZE = 10000.0      # a run trades the units this money bought at the first bar, always the same number


def node() -> list:
    """the command with the rights it leaves: reading the shims and the run folder, writing the run folder"""
    exe = shutil.which("node")
    if exe is None:
        raise SystemExit("Node.js is not installed")
    v = tuple(int(x) for x in subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")[:2])
    if v < (20, 0):
        raise SystemExit(f"Node.js {v} is too old: its permission model came with 20")
    return [exe, "--permission" if v >= (23, 5) or (22, 13) <= v < (23, 0) else "--experimental-permission", "--no-warnings", "--max-old-space-size=3000"]


def repository(data, sha: str) -> dict:
    """{"path", "files": {repository path: local path}} of a method; empty without --data"""
    p = Path(data or ".") / "bots" / f"{sha}.json"
    if not data or not p.exists():
        return {"path": "", "files": {}}
    d = json.loads(p.read_text(encoding="utf-8"))
    return {"path": d["path"], "files": {k: str((Path(data) / "blobs" / b[:2] / b).resolve()) for k, b in d["files"].items()}}


def epoch_ms(frame) -> np.ndarray:
    return frame["date"].dt.tz_localize(None).dt.as_unit("s").astype("int64").to_numpy(dtype=float) * 1000


def columns(frame, path: str) -> dict:
    """time o h l c v one behind the other, as host.js reads them"""
    np.concatenate([epoch_ms(frame), *(frame[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))]).tofile(path)
    return {"file": path, "n": len(frame)}


def rows_of(steps, units: float, market: str) -> tuple:
    """(rows of trade_list, side still held) of [time ms, side, price]: a trade from each change of the side to the next"""
    rows, held = [], None
    stamp = lambda ms: pd.Timestamp(int(ms), unit="ms").strftime("%Y-%m-%d %H:%M:%S")     # noqa: E731
    for t, side, price in steps:
        if held is not None and side != held[1]:
            if held[1]:
                rows.append([stamp(held[0]), stamp(t), units, held[2], price, (price - held[2]) * held[1] * units, market, "long" if held[1] > 0 else "short", 0.0, 2])
            held = None
        if held is None:
            held = (t, side, price)
    return rows, held[1] if held else 0


def equity(steps, units: float, end_ms, close) -> np.ndarray:
    """the account at the close of every candle"""
    side, price = np.array([s[1] for s in steps], float), np.array([s[2] for s in steps], float)
    k = np.searchsorted(np.array([s[0] for s in steps], float), end_ms, "right")      # steps taken up to that close
    booked = np.concatenate([[0.0], np.cumsum(np.concatenate([[0.0], side[:-1] * np.diff(price)]))]) * units
    open_ = np.where(k > 0, np.concatenate([[0.0], side])[k] * (close - np.concatenate([[0.0], price])[k]), 0.0) * units
    return SIZE + booked[k] + open_


def result(r: dict, name: str, tf: str, mode: str, steps, end_ms, close, args) -> dict:
    units = SIZE / float(close[0])
    rows, left = rows_of(steps, units, r["market"])
    out = {"class": name, "status": "ok", "symbol": r["market"], "timeframe": tf, "mode": mode, "trades": len(rows), "orders": len(steps), "net": round(sum(q[5] for q in rows), 6),
           "deposit": SIZE, "open_at_end": left, "bars": len(close), "advices": r.get("advices", 0)}
    if r.get("limit"):
        out["time_limit"] = True
    if len(steps):
        e = equity(steps, units, end_ms, close)
        out["equity_dd"] = round(float(np.max(np.maximum.accumulate(np.maximum(e, SIZE)) - e)), 6)
        if args.equity:
            out["_equity"] = (pd.to_datetime(end_ms, unit="ms"), e)
    if args.trades:
        out["trade_list"] = rows
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--data", default=None)
    ap.add_argument("--markets", default="BTCUSD,ETHUSD,XAUUSD,NAS100,US500,EURUSD")
    ap.add_argument("--timeframes", default="15m,1h,4h,1d")
    ap.add_argument("--max-bars", type=int, default=250000)
    ap.add_argument("--time-limit", type=float, default=120.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    file = Path(args.file).resolve()
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    repo = repository(args.data, file.stem)
    path = repo["path"] or f"strategies/{file.name}"
    name = Path(path).stem
    out = {"file": str(file), "status": "error", "strategy": name, "repo_modules": sorted(repo["files"])}
    toml = None
    for k in sorted((k for k in repo["files"] if k.lower().endswith(f"/{name.lower()}.toml") or k.lower() == f"{name.lower()}.toml"), key=len):
        try:
            toml = tomllib.loads(Path(repo["files"][k]).read_text(encoding="utf-8-sig", errors="replace"))
            out["toml"] = k
            break
        except tomllib.TOMLDecodeError as e:
            out["toml_error"] = f"{k}: {e}"[:200]
    config = next((k for k in sorted(repo["files"], key=len) if k.split("/")[-1] == "sample-config.js"), None)
    charts, frames, t0 = [], {}, time.time()
    for market in args.markets.split(","):
        bars = BarSource(Path(args.bars), market)
        minutes = None
        if "trail" in text:
            minutes = columns(bars.frame(market, "1m"), str(run_dir / f"{market}_1m.f64")) | {"market": market, "step": 60000}
        for tf in args.timeframes.split(","):
            f = bars.frame(market, tf).tail(args.max_bars)
            if len(f) < 100:
                continue
            step = tf_seconds(tf) * 1000
            charts.append(columns(f, str(run_dir / f"{market}_{tf}.f64")) | {"market": market, "step": step, "minutes": minutes, "tf": tf})
            frames[market, step] = epoch_ms(f) + step, f["close"].to_numpy(dtype=float)
    # the file itself may lie anywhere: Node reads the run folder and the shims only
    local, modules = run_dir / "strategy.js", {}
    shutil.copyfile(file, local)
    for i, (k, p) in enumerate(sorted(repo["files"].items())):
        if k.endswith((".js", ".json")) and k != path:
            modules[k] = str(run_dir / f"module_{i}.js")
            shutil.copyfile(p, modules[k])
    job = {"platform": "gekko", "file": str(local), "path": path, "name": name, "modules": modules, "toml": toml, "configFile": modules.pop(config) if config in modules else None, "charts": charts,
           "seconds": args.time_limit, "out": str(run_dir / "host.json"), "config": {"tradingAdvisor": {"enabled": True, "method": name, "candleSize": 60, "historySize": 10}, "debug": True, "watch": {"asset": "BTC", "currency": "USD", "exchange": "simulated"}, "backtest": {}, "paperTrader": {}}}
    (run_dir / "job.json").write_text(json.dumps(job), encoding="utf-8")
    command = [*node(), f"--allow-fs-read={SHIM_ROOT / 'js'}{os.sep}*", f"--allow-fs-read={run_dir}{os.sep}*", f"--allow-fs-write={run_dir}{os.sep}*", str(SHIM_ROOT / "js" / "host.js"), str(run_dir / "job.json")]
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME")}

    def start() -> dict:
        try:
            for again in (1, 2):
                p = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=args.time_limit + 60, cwd=run_dir, env=env, check=False)
                if "ERR_ACCESS_DENIED" not in p.stderr or "job.json" not in p.stderr:
                    break
                out["node_refused"] = again      # seen once in 600 starts: the rights were given, the same command then ran
            return json.loads(Path(job["out"]).read_text(encoding="utf-8")) if Path(job["out"]).exists() else {"error": {"type": "NodeError", "msg": p.stderr[-500:]}}
        except subprocess.TimeoutExpired:
            return {"error": {"type": "hangs", "msg": f"no end after {args.time_limit + 60:.0f} s"}}

    host = start()
    if any("indicator" in k.lower() for k in modules) and not any(r.get("advices") for r in host.get("results") or []):      # [PLATFORM-INDICATORS]
        (run_dir / "job.json").write_text(json.dumps(job | {"standard": True}), encoding="utf-8")
        Path(job["out"]).unlink(missing_ok=True)
        other = start()
        if any(r.get("advices") for r in other.get("results") or []):
            host, out["indicators"] = other, "platform"
    for f in [*run_dir.glob("*.f64"), *run_dir.glob("module_*.js"), local, run_dir / "job.json", run_dir / "host.json"]:
        f.unlink(missing_ok=True)
    out.update({k: host[k] for k in ("settings", "settingsFrom", "section", "asked", "tradingAdvisor", "configError") if host.get(k)})
    results, names = [], {c["step"]: c["tf"] for c in charts}
    for r in host.get("results") or []:
        tf = names[r["step"]]
        if r.get("error"):
            results.append({"class": name, "status": "error", "symbol": r["market"], "timeframe": tf, "error": r["error"]})
            continue
        end_ms, close = frames[r["market"], r["step"]]
        n = r["candles"]
        results.append(result(r, r.get("name") or name, tf, "spot", r["fills"], end_ms[:n], close[:n], args))
        ways = r.get("ways") or []
        if ways and not any(f[0] not in {w[0] for w in ways} for f in r["fills"]):      # [BOTH-SIDES]
            results.append(result(r, r.get("name") or name, tf, "both sides", ways, end_ms[:n], close[:n], args))
    if results:
        out.update(results=results, status="ok" if any(r["status"] == "ok" for r in results) else "error")
        if out["status"] == "error":
            out["error"] = results[0]["error"]
    elif host.get("error"):
        out["error"] = host["error"]
    else:
        out["status"] = "no_strategy"
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
