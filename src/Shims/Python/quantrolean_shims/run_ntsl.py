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
"""Corpus worker: one file of strategies written in NTSL (Nelogica Profit), run on corpus markets.

    python run_ntsl.py --file <file> --run-dir <folder> [--bars <folder>[,<newer folder>]] [--markets NAS100,XAUUSD,...] [--timeframes 5m,15m,1h]
                       [--start 2025-01-01] [--end 2026-12-01] [--level auto|win|wdo|own] [--hours 0900-1825|all] [--time-limit 300] [--minute-way] [--sides <folder>] [--trades [--gaining]]

ntsl.py makes Python of the scripts, ntsl_market.py fills their orders as Profit's backtest does, ntsl_studies.py holds the indicators.
Every script of the file that sends orders runs on every market and timeframe (days without --hours).
--level: the price level a market is shown at; auto takes the dollar future's for a script that names it, else the index future's.
--minute-way: prices walk through the 1-minute bars of a bar (ntsl_market.py [MINUTE-WAY]) and not from its low to its high in one go, as
Profit's own backtest does; "by_minute" is the share of the bars whose minutes were at hand.
--sides: a folder with <market>_1m.sides.npz (time in seconds UTC, buy, sell, trades): the contracts bought and sold at market per minute, for
scripts that ask for them (ntsl_market.py [BY-SIDE]); bars of less than a day only. Without it such a script ends with an error.
--gaining: the list of trades only where they gain before costs (a script on bars of 5 minutes makes tens of thousands of them).
--time-limit (seconds) is shared out among the runs of the file; one that is not through by its share ends where it is ("until").

result.json: status ok | error | no_strategy; results: one entry per script, market and timeframe: trades, orders, net and equity_dd in
points of the market, level, until; trade_list: [entry UTC, exit UTC, units, entry, exit, gross, market, side, 0.0, number].
scripts: the file's scripts with their line and, where one is not run, the reason. Costs are not part of the result."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import ntsl, ntsl_market  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402

MARKETS = "NAS100,US500,GER40,XAUUSD,EURUSD,BTCUSD"
MINUTES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440}
DOLLAR = re.compile(r"(?i)\b(wdo|dol|dolar|mini.?dolar)\w*\b")
INDEX = re.compile(r"(?i)\b(win|ind|indice|ibov|mini.?indice)\w*\b")


def read(path: Path) -> str:
    raw = path.read_bytes()
    for how in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else how)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def bars(folders, name, tf) -> tuple:
    """the bars of the folders, the older first, one after the other"""
    parts = []
    for f in folders:
        p = Path(f) / f"{name}_{tf}.npz"
        if p.exists():
            z = np.load(p)
            x = [z[k] for k in ("time", "o", "h", "l", "c", "v")]
            if parts:
                later = x[0] > parts[-1][0][-1]
                x = [a[later] for a in x]
            parts.append(x)
    return tuple(np.concatenate(k) for k in zip(*parts)) if parts else ()


def seconds(day: str) -> int:
    return int(np.datetime64(day, "s").astype(np.int64))


def one(unit, m, name, tf, level, limit) -> dict:
    t0 = time.process_time()
    run = ntsl_market.Machine(unit, m, lambda: time.process_time() - t0 > limit)
    out = {"class": f"script{unit.line}", "status": "ok", "symbol": name, "timeframe": tf, "level": level}
    try:
        run.run()
    except ntsl_market.Late:
        out["time_limit"] = True
    fills = [(int(m.t[i]), q, p / m.scale) for i, q, p in run.fills]
    trades, left = round_trips(name, fills)
    out.update(trades=len(trades), orders=run.sent, net=round(sum(t[5] for t in trades), 6), equity_dd=round(ntsl_market.fall(m, run.fills), 6), most=run.most, open_at_end=abs(left),
               until=time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(m.t[run.now]))), seconds=round(time.process_time() - t0, 2))
    if ARGS.trades and (out["net"] > 0 or not ARGS.gaining):
        out["trade_list"] = trades
    return out


def main():
    t0 = time.time()
    file = Path(ARGS.file)
    out = {"file": str(file), "status": "no_strategy", "results": []}
    text = read(file)
    units = ntsl.units(text)
    level = ARGS.level if ARGS.level != "auto" else "wdo" if DOLLAR.search(text) and not INDEX.search(text) else "win"
    out["scripts"] = [{"line": u.line, "orders": u.orders, **({"error": u.error} if u.error else {})} for u in units]
    good = [u for u in units if not u.error]
    hours = None if ARGS.hours == "all" else tuple(int(x) for x in ARGS.hours.split("-"))
    tfs, names = ARGS.timeframes.split(","), ARGS.markets.split(",")
    share = ARGS.time_limit / max(len(good) * len(tfs) * len(names), 1)
    errors, fine, ways = [], {}, {}
    for tf in tfs:
        for name in names:
            b = bars(ARGS.bars.split(","), name, tf) if good else ()
            if not b:
                continue
            keep = b[0] < seconds(ARGS.end)
            m = ntsl_market.Market(name, MINUTES[tf], *(x[keep] for x in b), seconds(ARGS.start), level, hours)
            if ARGS.minute_way and tf != "1m":
                if name not in fine:
                    fine[name] = bars(ARGS.bars.split(","), name, "1m")[:5]
                if fine[name]:
                    ways[name, tf] = round(m.minutes_of(*fine[name]), 4)
            sides = Path(ARGS.sides or ".", f"{name}_1m.sides.npz")
            if ARGS.sides and tf != "1d" and sides.exists():
                with np.load(sides) as z:
                    m.sides_of(z["time"], buy=z["buy"], sell=z["sell"], trades=z["trades"])
            for u in good:
                try:
                    out["results"].append(one(u, m, name, tf, level, share))
                except Exception as e:  # noqa: BLE001 - what the script itself does wrong
                    errors.append({"type": type(e).__name__, "msg": str(e)[:300], "script": u.line, "market": name, "timeframe": tf})
    for r in out["results"]:
        if (r["symbol"], r["timeframe"]) in ways:
            r["by_minute"] = ways[r["symbol"], r["timeframe"]]
    if units:
        out["status"] = "ok" if out["results"] else "error"
    if errors:
        out["run_errors"] = errors[:20]
    if out["status"] == "error":
        first = next((u.error for u in units if u.error), None)
        out["error"] = {"type": "NtslError", "msg": first, "where": "translator"} if first else {**(errors[0] if errors else {"type": "NoBars", "msg": "no bars"}), "where": "strategy"}
    out["seconds"] = round(time.time() - t0, 2)
    Path(ARGS.run_dir).mkdir(parents=True, exist_ok=True)
    Path(ARGS.run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default=MARKETS)
    ap.add_argument("--timeframes", default="5m,15m,1h")
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--level", default="auto", choices=["auto", *ntsl_market.LEVELS])
    ap.add_argument("--hours", default="0900-1825")
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--minute-way", action="store_true")
    ap.add_argument("--sides")
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--gaining", action="store_true")
    ARGS = ap.parse_args()
    np.seterr(all="ignore")
    main()
