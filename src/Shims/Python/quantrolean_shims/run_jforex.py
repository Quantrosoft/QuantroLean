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
"""Worker: one strategy (Java) written for the JForex interface (IStrategy), run on bid and ask minutes.

  python -B run_jforex.py --file X.java --run-dir out --quotes <folder> [--data <folder>] [--markets OWN,EURUSD,XAUUSD]
      [--start 2025-01-01 --end 2026-12-01] [--deposit 10000] [--set name=value] [--trades] [--equity] [--time-limit 240]

The interface is that of the platform's public documentation (java/jforex, own code); java/host starts the program, javarun.py
compiles it, java/libraries has stand-ins for the public libraries such programs lean on (logs, mails and workbooks go nowhere,
dates work).

--quotes holds <MARKET>_t.npy (start of each minute, s), <MARKET>_x.npy (bid open high low close, ask open high low close) and
<MARKET>_v.npy (volume). A minute is four quotes: its open, the nearer extreme, the other one, its close.

- [ASKED-MARKETS] a program that asks whether an event is of a market it names gets the events of that market, as if the user had
  subscribed to it.
- [USERS-MARKETS] a program that sends no order and names several markets may count on the ones its user has open: it runs once more
  with all it names ("users_markets").
- The market OWN leaves the program as its author set it up: every instrument and period in its fields. Another market takes the
  place of the instrument in the program's fields; a program that names its instrument elsewhere runs only as OWN.
- onBar() hears of every period the platform tells of from one minute up and of the ones the program names. Bars of less than a
  minute are bars of a minute ([COARSER], "coarser" in the result); so are bars of a few ticks.
- An order gets the quote of the moment, a stop, a limit and a target their price when the market passes it inside a minute, else the
  first quote beyond. Orders for a market that has had no quote for ten minutes wait for its next one ([QUIET-MARKET]).
- The account is in dollars, leverage 1:100, everything is closed when more than half of the equity is margin. Where an order was
  refused or a position closed for want of margin, or the program has no trade and ends the process (System.exit), the result is of a
  second run with a hundred times the money and no limit of margin ([ENOUGH-MARGIN], "deposit"); "own_money" tells of the first.
- Times are GMT, as on the platform. A strategy whose constructor wants arguments (its author starts it with a launcher and a file of
  settings) gets the market, one hour, the times of the run and the defaults its code names ([OWN-SETTINGS]). A settings file
  (*.properties) of the repository the code names lies in the folder the program starts in.
- The spread is in the quotes; there is no commission and no swap.

--data is a folder with bots/<sha256>.json {"path": path in the repository, "root": folder of the repository's Java files}.
trade_list rows: entry, exit, units, entry price, exit price, profit in dollars, market, side, fee, number."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims import javarun  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

TICKS = {"XAUUSD": ("metal", 0.01), "XAGUSD": ("metal", 0.001), "BTCUSD": ("coin", 1.0), "ETHUSD": ("coin", 0.1)}
INDEX = {"DEUIDXEUR": "GER40", "USA30IDXUSD": "US30", "USATECHIDXUSD": "NAS100", "USA500IDXUSD": "US500", "GBRIDXGBP": "UK100"}
SAME_HASHES = ("-XX:+UnlockExperimentalVMOptions", "-XX:hashCode=3")      # sets of instruments keep one order from run to run
NOT_ENOUGH = "not enough margin"


def ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def result(r: dict, name: str, args) -> dict:
    """one run as the other workers write it"""
    out = {"class": name, "status": "ok", "symbol": r.get("instrument") or r["market"], "asked": r["market"], "timeframe": "own"}
    out |= {k: r[k] for k in ("minutes", "orders", "deposit", "own_money", "refused", "users_markets", "no_quotes", "margin_cuts", "coarser", "stopped_itself", "exited", "start_error", "lines", "text", "errors", "first_error", "time_limit", "open_at_end", "skipped")
            if r.get(k)}
    rows = r.get("trades") or []
    if rows and (r.get("net") is None or r.get("equity_dd") is None):
        return out | {"status": "error", "error": {"type": "account", "msg": "the account is not a number any more: amounts without bounds"}, "trades": 0}
    if r.get("skipped"):
        return out | {"status": "skipped", "trades": 0}
    if r.get("no_strategy") or r.get("error") or r.get("errors") and not rows:
        said = r.get("error") or r.get("first_error") or "no strategy a program can start"
        return out | {"status": "no_strategy" if r.get("no_strategy") else "error", "error": said, "trades": 0}
    out |= {"trades": len(rows), "net": round(r["net"], 6), "equity_dd": round(r["equity_dd"], 6)}
    if args.trades:
        out["trade_list"] = [[q[0] / 1000, q[1] / 1000, q[2], q[3], q[4], q[5], q[6], q[7], 0, i + 1] for i, q in enumerate(rows)]
    if args.equity and rows:
        out["_equity"] = (pd.to_datetime(r["times"], unit="ms"), r["worth"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--quotes", required=True)
    ap.add_argument("--data", default=None)
    ap.add_argument("--markets", default="OWN")
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--deposit", type=float, default=10000.0)
    ap.add_argument("--time-limit", type=float, default=240.0)
    ap.add_argument("--set", action="append", default=[], help="a field of the strategy: name=value")
    ap.add_argument("--trades", action="store_true")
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
    classes = javarun.layer("jforex")
    copy, name = javarun.stage(file, bot["path"], Path(args.data) / bot["root"] if bot["root"] else None, source, "com.dukascopy")
    said = "no class in the file" if copy is None else javarun.javac([copy], program, [source], [classes])
    if said:
        out.update(status="no_strategy" if copy is None else "error", error={"type": "compile", "msg": said.replace(str(source), "")[:3000]})
    else:
        used = {p.relative_to(program).with_suffix("").as_posix().split("$")[0] for p in program.rglob("*.class")}
        code = [javarun.clean(javarun.read(source / f"{k}.java")) for k in sorted(used, key=lambda k: k != name.replace(".", "/")) if (source / f"{k}.java").exists()]
        named = [m for c in code for m in re.findall(r"\bInstrument\s*\.\s*([A-Z0-9]{6,})\b", c)]
        periods = sorted({m for c in code for m in re.findall(r"\bPeriod\s*\.\s*([A-Z_]{4,})\b", c)} - {"COMPARATOR"})
        markets = args.markets.split(",")
        quotes = Path(os.path.abspath(args.quotes))
        named = [m for m in named if (quotes / f"{INDEX.get(m, m)}_x.npy").exists()]
        files = [p for p in (Path(args.data) / bot["root"]).rglob("*.properties") if any(p.name in c for c in code)] if bot["root"] else []
        job = {"job": "qljava.jforex.Run", "class": name, "sizes": 0, "start": ms(args.start), "end": ms(args.end), "quotes": quotes.as_posix(), "deposit": args.deposit, "instrument": next(iter(named), "EURUSD"),
               "periods": ",".join(periods)}
        job["also"] = ",".join(sorted({m for c in code for q in re.findall(r"\bInstrument\s*\.\s*([A-Z0-9]{6,})\s*(?:\.\s*equals\s*\(|[!=]=)|(?:\bequals\s*\(\s*|[!=]=\s*)Instrument\s*\.\s*([A-Z0-9]{6,})\b", c) for m in q if m in named}))      # [ASKED-MARKETS]
        for m in markets:
            kind, tick = TICKS.get(m, ("index", 0.1) if m in INDEX.values() else ("fx", 0.0001))
            job[f"market.{m}"] = f"{kind}|{tick}"
        job |= {f"set.{k}": v for k, _, v in (s.partition("=") for s in args.set)}
        for c in code:      # [OWN-SETTINGS]
            for k, _, v in re.findall(r'\bgetProperty\(\s*"([\w.]+)"\s*(,\s*"([^"]*)")?', c):
                v = v or ("EURUSD" if re.search("pair|instrument", k, re.I) and not re.search("skip", k, re.I) else "")
                if v:
                    job.setdefault(f"props.{k}", {"no": "yes", "false": "true"}.get(v, v) if k.endswith("Setup") else v)
        host = javarun.launch(job | {"markets": ",".join(markets)}, run_dir, classes, program, args.time_limit, SAME_HASHES, "GMT", files)
        runs = host.get("results") or []
        shown = sorted(set(named) - {job["instrument"]})
        if shown and any(r["market"] == "OWN" and not r.get("orders") and not r.get("trades") for r in runs):      # [USERS-MARKETS]
            also, job["also"] = job["also"], ",".join(shown)
            again = javarun.launch(job | {"markets": "OWN"}, run_dir, classes, program, args.time_limit, SAME_HASHES, "GMT", files)
            wide = next((r for r in again.get("results") or [] if r.get("orders")), None)
            if wide:
                runs = [wide | {"users_markets": shown} if r["market"] == "OWN" else r for r in runs]
            else:
                job["also"] = also
                said = again.get("error") or next((r.get("error") or r.get("first_error") for r in again.get("results") or []), None)
                if said:
                    out["users_markets_error"] = str(said)[:600]
        poor = [r["market"] for r in runs if r.get("margin_cuts") or NOT_ENOUGH in (r.get("refused") or {}) or r.get("exited") and not r.get("trades")]
        if poor:      # [ENOUGH-MARGIN]
            again = javarun.launch(job | {"markets": ",".join(poor), "deposit": args.deposit * 100, "margin": "no"}, run_dir, classes, program, args.time_limit, SAME_HASHES, "GMT", files)
            rich = {r["market"]: r for r in again.get("results") or []}
            runs = [rich[r["market"]] | {k: r[k] for k in ("users_markets",) if r.get(k)} | {"own_money": {k: r.get(k) for k in ("trades", "net", "refused", "margin_cuts") if r.get(k)}} if r["market"] in rich else r for r in runs]
        results = [result(r, name.split(".")[-1], args) for r in runs]
        if results:
            out["results"] = results
            out["status"] = next((s for s in ("ok", "error", "no_strategy", "skipped") if any(r["status"] == s for r in results)), "error")
            if out["status"] != "ok":
                out["error"] = next((r["error"] for r in results if r.get("error")), None)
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
