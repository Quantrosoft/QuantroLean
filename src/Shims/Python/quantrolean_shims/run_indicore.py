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
"""Worker: one Lua strategy of the Indicore platform (FXCM Trading Station / Marketscope), run on bid and ask minutes.

  python -B run_indicore.py --file X.lua --run-dir out --quotes <folder> [--indicators <folder>] [--data <folder>]
      [--markets EURUSD,XAUUSD] [--timeframes own,H1] [--start 2025-01-01 --end 2026-12-01] [--deposit 10000] [--set name=value]
      [--trades] [--equity] [--time-limit 240]

js/lua.js translates the Lua to JavaScript, js/indicore*.js are the platform: written from its public documentation, own code. Node.js
runs it with leave to read the files of the job and to write the run folder, nothing else.

--quotes holds <MARKET>_t.npy (start of each minute, s), <MARKET>_x.npy (bid open high low close, ask open high low close) and
<MARKET>_v.npy (volume). A minute is four quotes: its open, the nearer extreme, the other one, its close.

- A strategy keeps the values its author set. What a user has to fill in is filled in: the account, the switch that lets it trade
  ("settings" of the result), the instrument.
- The time frame "own" is the author's; another one takes the place of the smallest of the strategy's periods, the larger ones keep
  their distance ("periods", "own"). A strategy whose own periods are the ones asked for, or that has none, runs once.
- [EACH-CHOICE] many strategies come with "no action" for each of their signals, the user decides: where such a one sends no order, it
  runs once for each pair of opposite signals, the one upwards buys, the one downwards sells ("choice").
- --indicators is a folder with the indicators strategies name: <NAME>.lua anywhere below it. Where several have a name, the one is taken
  that fits the call: the kinds of its parameters, the outputs and parameters the strategy speaks of, the newest (the number of the
  folder it lies in). The ones that came with the platform are part of js/indicore_indicators.js; "missing" lists
  what neither has.
- Currencies trade in lots of 1000, the rest in single contracts; the account is in dollars, 1:100, trades both ways, and takes stops
  and limits of a trade. Orders are carried out when the call that sent them has returned.
- Where an order was refused or a position closed for want of margin, the result is of a second run with a hundred times the money and
  no limit of margin ([ENOUGH-MARGIN], "deposit"); "own_money" tells of the first.
- An error in a call of the strategy is counted ("errors", "first_error") and the run goes on. The platform would have stopped it.
- Dates are New York's, a trading day starts at 17:00. The spread is in the quotes; there is no commission and no swap.

trade_list rows: entry, exit, units, entry price, exit price, profit in dollars, market, side, fee, number."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims import jsrun  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

POOR = "not enough usable margin"
KEEP = ("title", "settings", "choice", "periods", "own", "minutes", "orders", "deposit", "own_money", "refused", "margin_cuts", "alerts", "said", "indicators", "missing", "unknown", "stopped_itself", "stopped_by_errors", "errors", "first_error", "time_limit",
        "open_at_end")


def seconds(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def library(folder: Path) -> dict:
    """{NAME: files, the newest first} of the indicators below the folder, kept in <folder>/indicators.json"""
    kept = folder / "indicators.json"
    if kept.exists():
        return {k: [str(folder / q) for q in v] for k, v in json.loads(kept.read_text(encoding="utf-8")).items()}
    found = {}
    for p in folder.rglob("*.[lL][uU][aA]"):
        text = p.read_bytes()
        if b"indicator:name" in text:
            number = max((int(x) for x in p.parts if x.isdigit()), default=0)
            found.setdefault(p.stem.upper(), {}).setdefault(b"".join(text.split()), []).append((number, p.relative_to(folder).as_posix()))
    best = {k: [q[1] for q in sorted((max(same) for same in v.values()), reverse=True)] for k, v in sorted(found.items())}
    part = folder / f"indicators.{os.getpid()}.part"
    part.write_text(json.dumps(best), encoding="utf-8")
    try:
        os.replace(part, kept)
    except PermissionError:      # another worker has just written it and somebody reads it
        part.unlink()
    return {k: [str(folder / q) for q in v] for k, v in best.items()}


def result(r: dict, name: str, args) -> dict:
    """one run as the other workers write it"""
    r["choice"] = (r.get("chart") or {}).get("choice")
    out = {"class": " ".join([name, *(f"{k}={v}" for k, v in (r["choice"] or {}).items())]), "status": "ok", "symbol": r["market"], "timeframe": r["timeframe"]} | {k: r[k] for k in KEEP if r.get(k)}
    rows = r.get("trades") or []
    if r.get("error") or r.get("errors") and not rows:
        return out | {"status": "no_strategy" if r.get("no_strategy") else "error", "error": r.get("error") or r["first_error"], "trades": 0}
    out |= {"trades": len(rows), "net": r["net"], "equity_dd": r["equity_dd"]}
    if args.trades:
        out["trade_list"] = [[*q, 0, i + 1] for i, q in enumerate(rows)]
    if args.equity and rows:
        out["_equity"] = (pd.to_datetime(r["times"], unit="ms"), r["worth"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--quotes", required=True)
    ap.add_argument("--indicators", default=None)
    ap.add_argument("--data", default=None, help='a folder with bots/<sha256>.json {"path": path in the repository}')
    ap.add_argument("--markets", default="EURUSD")
    ap.add_argument("--timeframes", default="own")
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--deposit", type=float, default=10000.0)
    ap.add_argument("--time-limit", type=float, default=240.0)
    ap.add_argument("--set", action="append", default=[], help="a parameter of the strategy: name=value")
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    args = ap.parse_args()
    run_dir, file, t0 = Path(os.path.abspath(args.run_dir)), Path(os.path.abspath(args.file)), time.time()
    run_dir.mkdir(parents=True, exist_ok=True)
    known = Path(args.data or ".") / "bots" / f"{file.stem}.json"
    path = json.loads(known.read_text(encoding="utf-8"))["path"] if args.data and known.exists() else file.name
    name = re.sub(r"\.lua$", "", path.split("/")[-1], flags=re.I)
    quotes, shelf = Path(os.path.abspath(args.quotes)), Path(os.path.abspath(args.indicators)) if args.indicators else None
    markets = sorted(p.name[:-6] for p in quotes.glob("*_x.npy"))
    job = {"file": str(file), "name": name, "quotes": quotes.as_posix(), "start": seconds(args.start), "end": seconds(args.end), "deposit": args.deposit, "markets": markets,
           "indicators": library(shelf) if shelf else {}, "modules": {}, "set": {k: v for k, _, v in (s.partition("=") for s in args.set)},
           "charts": [{"market": m, "timeframe": None if tf == "own" else tf} for m in args.markets.split(",") for tf in args.timeframes.split(",")]}
    out = {"file": str(file), "status": "error", "path": path}
    folders = [file.parent, quotes, *([shelf] if shelf else [])]

    def start(charts, **more):
        return jsrun.call(job | {"charts": charts, "seconds": args.time_limit} | more, run_dir, args.time_limit * 1.2 + 60, out, "indicore.js", folders)

    host = start(job["charts"])
    runs = host.get("results") or []
    poor = [i for i, r in enumerate(runs) if r.get("margin_cuts") or POOR in (r.get("refused") or {})]
    if poor:      # [ENOUGH-MARGIN]
        again = start([runs[i]["chart"] for i in poor], deposit=args.deposit * 100, margin=False).get("results") or []
        for i, r in zip(poor, again):
            first = runs[i]
            runs[i] = r | {"deposit": args.deposit * 100, "own_money": {"trades": len(first.get("trades") or [])} | {k: first[k] for k in ("net", "refused", "margin_cuts") if first.get(k)}}
    if runs:
        out["results"] = [result(r, name, args) for r in runs if not r.get("same")]
        out["status"] = next(s for s in ("ok", "error", "no_strategy") if any(r["status"] == s for r in out["results"]))
        if out["status"] != "ok":
            out["error"] = next(r["error"] for r in out["results"] if r.get("error"))
    else:
        out["error"] = host.get("error") or "no result"
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
