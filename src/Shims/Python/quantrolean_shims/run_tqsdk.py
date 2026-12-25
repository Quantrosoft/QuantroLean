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
"""Corpus worker: one Python program written for TqSdk (Chinese futures), run on corpus markets.

    python run_tqsdk.py --file <program.py> --run-dir <folder> [--bars <folder>[,<newer folder>]] [--markets XAUUSD,NAS100,...]
                        [--start 2025-01-01] [--end 2026-12-01] [--time-limit 300] [--modules <folder>] [--data <folder>] [--trades] [--equity]

tqsdk_names.py stands in the library's place, simclock.py in the clock's; what makes a whole program start (settings, passwords it asks
the environment for, main functions, windows, chats) is that of run_mt5_python.py. Each market of --markets is a run of its own, in a
process of its own; the program's first contract is that market, further ones are the next of the list.

--bars takes several folders of minutes, the older first: a program's candles reach back before --start.
A program that is too slow for --time-limit (seconds, per market) goes on in larger steps ("grain"), at last it ends where it is.

result.json: status ok | error | no_market | no_strategy; results: one entry per market and connection (a program that opens a second one,
for its next set of parameters, has a second entry, up to four): trades, orders, net and equity_dd in points of the market times units,
contracts {author's: market}, timeframes (seconds), refused orders by reason;
trade_list: [entry UTC, exit UTC, units, entry, exit, gross, market, side, 0.0, number]. Costs are not part of the result."""
from __future__ import annotations

import argparse
import builtins
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import run_mt5_python as host, simclock, tqsdk_names  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402

MARKETS = "XAUUSD,NAS100,EURUSD,BTCUSD,SPOTCRUDE"


def equity(base, begin: int, contracts) -> tuple:
    """(minutes, equity at each close, largest fall at the minutes' worst prices): points of the markets times units"""
    n = len(base.t) - begin
    close, worst, best = np.zeros(n), np.zeros(n), np.zeros(n)
    for c in contracts:
        pos, cash, m = np.zeros(n + 1), np.zeros(n + 1), c.market
        for i, q, px in c.held:
            pos[min(i - begin, n)] += q
            cash[min(i - begin, n)] -= q * px
        pos, cash = np.cumsum(pos)[:n], np.cumsum(cash)[:n]
        k = slice(begin, None) if m is base else np.clip(np.searchsorted(m.t, base.t[begin:], "right") - 1, 0, None)
        high, low, last = m.h[k], m.l[k], m.c[k]
        close += cash + pos * last
        worst += cash + np.where(pos > 0, pos * low, pos * high)
        best += cash + np.where(pos > 0, pos * high, pos * low)
    top = np.maximum.accumulate(np.maximum(np.maximum(close, best), 0.0))
    return pd.to_datetime(base.t[begin:], unit="s"), close, float(np.max(np.r_[0.0, top - np.minimum(worst, close)]))


class Run(host.Run):
    own_packages, usual = host.OWN_PACKAGES | {"tqsdk"}, ("KQ.m@SHFE.rb", "M15")

    def connect(self, begin) -> dict:
        names = ARGS.markets.split(",")
        s = tqsdk_names.S = self.term = tqsdk_names.Session(ARGS.bars.split(","), names, begin(ARGS.start), begin(ARGS.end))
        f = s.market.f
        self.seen = (0.0, 0.0)
        self.clock = s.clock = simclock.Clock(float(f[s.market.begin]), float(f[-1]) + 60, lambda t: t, self.move, self.finish, lambda t: 0, tqsdk_names.BEIJING)
        s.limit, s.pace, s.most = self.late, self.pace, ARGS.max_runs
        made = tqsdk_names.modules()
        for name in ("TqApi", "TqAuth", "TqSim", "TqKq", "TqAccount", "TqBacktest", "TargetPosTask", "BacktestFinished"):     # a name the program uses and forgot to import
            setattr(builtins, name, getattr(made["tqsdk"], name))
        return made

    def late(self) -> bool:
        if simclock.REAL_TIME() - self.t0 < ARGS.time_limit:
            return False
        self.out["time_limit"] = True
        self.clock.end = self.clock.now
        return True

    def pace(self, share: float) -> None:
        spent = simclock.REAL_TIME() - self.t0
        if not self.seen[1]:
            self.seen, self.look = (share, spent), spent + 1.0
        elif spent >= self.look and share > self.seen[0]:
            self.look = spent + max(ARGS.time_limit / 40, 2)
            need = (spent - self.seen[1]) * (1 - share) / (share - self.seen[0]) / max(0.9 * ARGS.time_limit - spent, 1)
            if need > 1:
                self.term.coarser(need)
            self.seen = (share, spent)

    def move(self, moment) -> None:
        self.term.reach(moment)
        self.late()

    def collect(self) -> None:
        s, results = self.term, []
        if s.markets and not s.kept:
            s.keep()
        for q in s.runs:
            used = [c for c in q["contracts"].values() if c.held]
            trades = sorted((t for c in used for way in ("long", "short") for t in round_trips(c.market.name, c.fills[way])[0]), key=lambda t: (t[1], t[0]))
            for i, t in enumerate(trades):
                t[9] = i + 1
            r = {"class": Path(ARGS.file).stem[:12], "status": "ok", "symbol": s.market.name, "trades": len(trades), "orders": sum(len(c.held) for c in used), "asked_orders": len(q["orders"]),
                 "net": round(sum(t[5] for t in trades), 6), "deposit": q["deposit"], "contracts": {k: c.market.name for k, c in q["contracts"].items()}, "timeframes": sorted({x.seconds for x in q["serials"]}),
                 "open_at_end": round(sum(abs(sum(f[1] for f in c.fills[way])) for c in used for way in ("long", "short")), 6), "grain": q["grain"], **({"openings_only": True} if q["half"] else {}), "steps": q["moves"], "skipped": q["skipped"],
                 "refused": dict(q["refused"]), "until": time.strftime("%Y-%m-%d %H:%M", host.gmtime(int(s.market.t[min(q["b"], len(s.market.t) - 1)])))}
            if q["ticks"]:
                r["mode"] = "ticks of bars"
            if used:
                stamps, close, dd = equity(s.market, s.market.begin, used)
                r["equity_dd"] = round(dd, 6)
                if ARGS.equity:
                    r["_equity"] = (stamps, close)
            else:
                r["equity_dd"] = 0.0
            if ARGS.trades:
                r["trade_list"] = trades
            results.append(r)
        some = [r for r in results if r["trades"]] or results[:1]
        if some:
            self.out["results"] = some
        self.out.update(clock_steps=self.clock.steps, connections=s.markets)


def all_markets() -> None:
    """a process for each market"""
    t0, out, names = time.time(), None, ARGS.markets.split(",")
    for i, m in enumerate(names):
        folder = Path(ARGS.run_dir).resolve() / m
        folder.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), *sys.argv[1:], "--one", "--run-dir", str(folder), "--markets", ",".join(names[i:] + names[:i])]
        try:
            subprocess.run(cmd, stdin=subprocess.DEVNULL, timeout=ARGS.time_limit + 120)
            one = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            one = {"file": ARGS.file, "status": "error", "error": {"type": type(e).__name__, "msg": str(e)[:300], "where": "worker"}}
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
        if one["status"] in ("no_strategy", "no_market") or one["status"] == "error" and (one.get("error") or {}).get("where") == "missing-module":
            break
    out["file"], out["seconds"] = ARGS.file, round(time.time() - t0, 2)
    Path(ARGS.run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default=MARKETS)
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--max-runs", type=int, default=4)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--data", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--one", action="store_true", help="only the first market, in this process")
    ARGS = host.ARGS = ap.parse_args()
    ARGS.quotes = None
    if not ARGS.one:
        all_markets()
        sys.exit(0)
    np.seterr(all="ignore")
    r = Run()
    r.go()
    os._exit(0)         # threads a program left behind do not hold the worker
