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
"""Run one strategy page of the FMZ platform whose source is Python over the minutes of the corpus bars.

    python run_fmz_python.py --file <page.md | strategy.py> --run-dir <folder> [--bars <folder>] [--markets BTCUSD,ETHUSD,...] [--time-limit 240]
                             [--modules <folder>] [--trades] [--equity]

fmz_names.py stands in the platform's place, simclock.py in the clock's; what makes a whole program start is that of run_mt5_python.py. Which
exchange a program is given, its arguments and the form of the result are those of run_fmz.py, the worker of the JavaScript pages. Each market
is a run of its own, in a process of its own; a spot program that trades nothing runs once more with half of its money in the coin ("mode").

[COARSER] a program that is too slow for --time-limit looks at the market in larger steps from then on ("grain", seconds, at the end)."""
from __future__ import annotations

import argparse
import builtins
import json
import os
import re
import subprocess
import sys
import time
import types
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import cputime, fmz_names, machine, python2, run_fmz, run_mt5_python as host, simclock  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402

FENCE = re.compile(r"``` ?python[^\n]*\n(.*?)```", re.S | re.I)
COMMENTS = re.compile(r"'''.*?'''|\"\"\".*?\"\"\"|#[^\n]*", re.S)
LEAD = 30 * 86400       # what a program may look back on at its first moment, or 60 of its bars


class Used:
    """what the host asks a terminal for: here main() is always to be called, and once"""
    markets: list = []
    asked: dict = {}


def find_start(space: dict, file: str):
    """init(), then main(), or onTick() again and again"""
    first, whole, tick = (space.get(k) if callable(space.get(k)) else None for k in ("init", "main", "onTick"))

    def begin():
        if first:
            first()
        if whole:
            return whole()
        while True:
            tick()
            builtins.Sleep(500)

    return ("main" if whole else "onTick", begin) if whole or tick else (None, None)


class Run(host.Run):
    usual = ("BTC_USDT", "M15")

    def connect(self, begin) -> dict:
        import talib
        text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
        self.term, name = Used(), ARGS.markets.split(",")[0]
        have = BarSource(Path(ARGS.bars), name).available
        symbols = [name] + [m for m in run_fmz.COINS if m != name and m in have and (len(PAGE["exchanges"]) > 1 or "SetCurrency" in text or "CreateOrder" in text or "IO(" in text)]
        self.frames: dict = {}

        def frames(market):
            if market not in self.frames:
                self.frames[market] = BarSource(Path(ARGS.bars), market).frame(market, "1m")
            return self.frames[market]

        period = run_fmz.seconds_of(PAGE["head"].get("period"))
        t, lead = fmz_names.Market(name, frames(name)).t, max(LEAD, 60 * period)
        self.sim = sim = fmz_names.Simulation(frames, PAGE["exchanges"], symbols, period, ARGS.stock, float(t[0]) + lead)
        self.clock = simclock.Clock(float(t[0]) + lead, float(t[-1]) + 60, sim.forward, self.move, self.finish)
        self.clock.grain, self.look, self.seen = 60, 0.0, None
        sim.open(self.clock)
        names = fmz_names.platform(sim, talib) | PAGE["arguments"]
        for x in fmz_names.unknown(text, names):
            names[x] = sim.asked[x] = fmz_names.guess(x)
        for k, v in names.items():
            setattr(builtins, k, v)
        return {}

    def once(self, code, text, modules) -> dict:
        mod = sys.modules["__main__"] = types.ModuleType("__main__")
        mod.__file__ = ARGS.file
        self.runs += 1
        python2.execute(types.SimpleNamespace(origin=ARGS.file), mod, text, "python2" in (self.out.get("source_steps") or ()))
        return mod.__dict__

    def move(self, moment) -> None:
        self.sim.reach(moment)
        spent, clock = self.spent(), self.clock
        if self.seen is None:       # reading the bars is not the program's pace
            self.look, self.seen = spent + 2, (moment, spent)
        if spent > self.look:       # [COARSER]
            self.look = spent + max(ARGS.time_limit / 40, 2)
            pace = (moment - self.seen[0]) / max(spent - self.seen[1], 0.01)
            need = (clock.end - moment) / max(pace * (0.9 * ARGS.time_limit - spent), 1.0)
            if need > 1:
                clock.grain = int(min(max(clock.grain * need, clock.grain + 60), 14400) // 60 * 60)
            self.seen = (moment, spent)
        if spent > ARGS.time_limit and clock.end > moment:
            self.out["time_limit"] = True
            clock.end = moment

    def collect(self) -> None:
        sim, out, market = self.sim, self.out, self.sim.symbols[0]
        failed = out.get("main_error")
        if not self.ran or failed and not sim.fills:
            return
        closes = {}
        for m in {market} | {f[1] for f in sim.fills}:
            hours = BarSource(Path(ARGS.bars), m).frame(m, "1h")
            closes[m] = run_fmz.epoch_ms(hours) + 3_600_000, hours["close"].to_numpy(dtype=float)
        q = run_fmz.entry(PAGE["strategy"], market, "half in the coin" if ARGS.stock else "from money", [[t * 1000, m, u, px] for t, m, u, px in sim.fills], closes, ARGS.trades, ARGS.equity)
        q |= {"grain": self.clock.grain, "steps": self.clock.steps, "until": time.strftime("%Y-%m-%d %H:%M", host.gmtime(int(self.clock.now)))}
        q |= {k: v for k, v in (("asked", sim.asked), ("refused", dict(sim.refused)), ("foreign", sorted(sim.foreign)), ("lines", sim.lines), ("calls", dict(sim.asked_for)), ("stopped_by", failed)) if v}
        out["results"] = [q]


def all_markets() -> None:
    """a process for each market"""
    t0, out, futures = time.time(), None, PAGE["exchanges"][0].startswith("Futures_")
    for m in ARGS.markets.split(","):
        for stock in (0.0,) if futures else (0.0, fmz_names.MONEY / 2):
            folder = Path(ARGS.run_dir).resolve() / m
            folder.mkdir(parents=True, exist_ok=True)
            cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), *sys.argv[1:], "--one", "--run-dir", str(folder), "--markets", m, "--stock", str(stock)]
            try:
                cputime.run(cmd, ARGS.time_limit + 120, stdin=subprocess.DEVNULL)
                one = json.loads((folder / "result.json").read_text(encoding="utf-8"))
            except (OSError, ValueError, subprocess.TimeoutExpired) as e:
                one = {"status": "error", "error": {"type": type(e).__name__, "msg": str(e)[:300], "where": "worker"}}
            if one["status"] == "no_strategy" or one["status"] == "ok" and one["results"][0]["orders"]:
                break
        for r in one.get("results") or []:
            if r.get("equity_file"):
                r["equity_file"] = f"{m}/{r['equity_file']}"
        if out is None:
            out = one
        elif one.get("results"):
            if out.get("results"):
                out["results"] += one["results"]
            else:
                out = one
        if one["status"] == "no_strategy":
            break
    out |= {"file": ARGS.file, "seconds": round(time.time() - t0, 2), **{k: PAGE[k] for k in ("strategy", "arguments", "exchanges")}}
    Path(ARGS.run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def read_page(file: Path) -> dict:
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    code, given, head = run_fmz.page(text, FENCE)
    title = re.search(r"> Name\s+(.+)", text)
    return {"code": code, "arguments": given, "head": head, "exchanges": run_fmz.exchanges(COMMENTS.sub("", code), head), "strategy": title[1].strip() if title else file.stem}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default="BTCUSD,ETHUSD,XAUUSD,NAS100")
    ap.add_argument("--time-limit", type=float, default=240.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--data", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--one", action="store_true", help="only the first market, in this process")
    ap.add_argument("--stock", type=float, default=0.0, help="money a spot account holds in the coin at the start")
    ARGS = host.ARGS = ap.parse_args()
    ARGS.start, ARGS.end = "2025-01-01", "2026-12-01"       # the host's; connect() takes those of the bars
    PAGE = read_page(Path(ARGS.file))
    if not ARGS.one:
        all_markets()
        sys.exit(0)
    np.seterr(all="ignore")
    os.makedirs(ARGS.run_dir, exist_ok=True)
    local = Path(ARGS.run_dir).resolve() / "strategy.py"
    local.write_text(PAGE["code"], encoding="utf-8")
    ARGS.file = str(local)
    host.find_start = find_start
    Run().go()
    machine.leave()     # threads a program left behind do not hold the worker
