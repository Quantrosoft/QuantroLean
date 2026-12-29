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
"""Corpus worker: one file of strategies written in a Chinese formula language (Wenhua's My language, Tongdaxin) or in TradeBlazer's, run on corpus markets.

    python run_formula.py --file <file> --run-dir <folder> [--bars <folder>] [--markets NAS100,XAUUSD,...] [--timeframes 5m,15m,1h,1d]
                          [--start 2025-01-01] [--end 2026-12-01] [--time-limit 300] [--trades [--gaining]]

formula.py makes one Python function of a formula, formula_market.py runs it, formula_studies.py holds the languages' functions; tradeblazer.py does both for
TradeBlazer's scripts (Params, Vars, Begin ... End).
Every formula of the file that sends orders runs on every market and timeframe; one that looks at the clock runs in a day's session, and not on days.
--gaining: the list of trades only where they gain before costs. --time-limit (seconds): what is not begun by then is left out ("cut").

result.json: status ok | error | no_strategy; results: one entry per formula, market and timeframe: trades, orders, net and equity_dd in points of the market;
trade_list: [entry UTC, exit UTC, units, entry, exit, gross, market, side, 0.0, number].
scripts: the file's formulas with their line, orders, the values chosen for parameters ("asked") and, where one is not run, the reason. Costs are not part of the result."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import formula, formula_market, tradeblazer  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402

MARKETS = "NAS100,US500,GER40,XAUUSD,EURUSD,BTCUSD"
MINUTES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440}


def read(path: Path) -> str:
    raw = path.read_bytes()
    for how in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else how)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def bars(folder, name, tf, end):
    p = Path(folder) / f"{name}_{tf}.npz"
    if not p.exists():
        return None
    with np.load(p) as z:
        keep = z["time"] < end
        return [z[k][keep] for k in ("time", "o", "h", "l", "c", "v")]


def seconds(day: str) -> int:
    return int(np.datetime64(day, "s").astype(np.int64))


def main():
    t0 = time.time()
    file = Path(ARGS.file)
    out = {"file": str(file), "status": "no_strategy", "results": []}
    text = read(file)
    engine = tradeblazer if tradeblazer.is_script(text) else formula_market
    units = tradeblazer.units(text) if engine is tradeblazer else formula.units(text)
    out["scripts"] = [{"line": u.line, "orders": u.orders, **({"error": u.error} if u.error else {}), **({"asked": u.asked} if u.asked else {}), **({"day": True} if u.day else {}), **({"live": True} if u.live else {})} for u in units]
    good, errors, walks = [u for u in units if not u.error], [], {}
    for u in good:
        try:
            walks[id(u)] = engine.build(u)
        except Exception as e:  # noqa: BLE001 - told in the result
            errors.append({"type": type(e).__name__, "msg": str(e)[:300], "script": u.line})
    good = [u for u in good if id(u) in walks]
    begin, end = seconds(ARGS.start), seconds(ARGS.end)
    for name in ARGS.markets.split(","):
        fine = bars(ARGS.bars, name, "1m", end) if any(u.live for u in good) else None
        for tf in ARGS.timeframes.split(","):
            if time.time() - t0 > ARGS.time_limit:
                out["cut"] = True
                break
            made = {}
            for u in good:
                day = u.day and MINUTES[tf] <= 60
                if u.day and not day:
                    continue
                late = day and engine is tradeblazer and u.late
                if (day, late) not in made:
                    x = bars(ARGS.bars, name, "30m" if day and tf == "1h" else tf, end)
                    made[day, late] = formula_market.Market(name, MINUTES[tf], x, begin, day, fine, late) if x is not None and len(x[0]) > 100 else None
                m = made[day, late]
                if m is None or not len(m.t):
                    continue
                try:
                    out["results"].append(one(engine, u, walks[id(u)], m, tf))
                except Exception as e:  # noqa: BLE001 - what the formula itself does wrong
                    errors.append({"type": type(e).__name__, "msg": str(e)[:300], "script": u.line, "market": name, "timeframe": tf})
    if units:
        out["status"] = "ok" if out["results"] else "error"
    if errors:
        out["run_errors"] = errors[:20]
    if out["status"] == "error":
        first = next((u.error for u in units if u.error), None)
        out["error"] = {"type": "FormulaError", "msg": first, "where": "translator"} if first else {**(errors[0] if errors else {"type": "NoBars", "msg": "no bars"}), "where": "strategy"}
    out["seconds"] = round(time.time() - t0, 2)
    Path(ARGS.run_dir).mkdir(parents=True, exist_ok=True)
    Path(ARGS.run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def one(engine, u, walk, m, tf) -> dict:
    when, q, price, step, closes = engine.run(u, walk, m)
    trades, left = round_trips(m.name, [(int(a), float(b), float(c) / m.scale) for a, b, c in zip(when, q, price)])
    r = {"class": f"script{u.line}", "status": "ok", "symbol": m.name, "timeframe": tf, "trades": len(trades), "orders": len(q), "net": round(sum(x[5] for x in trades), 6),
         "equity_dd": round(formula_market.fall(q, price, step, closes) / m.scale, 6), "open_at_end": abs(left), **({"session": "day"} if m.day else {})}
    if ARGS.trades and (r["net"] > 0 or not ARGS.gaining):
        r["trade_list"] = trades
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default=MARKETS)
    ap.add_argument("--timeframes", default="5m,15m,1h,1d")
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--gaining", action="store_true")
    ARGS = ap.parse_args()
    np.seterr(all="ignore")
    main()
