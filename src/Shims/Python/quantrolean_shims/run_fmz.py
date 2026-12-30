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
"""Worker: one strategy written for the FMZ platform (formerly BotVS) in JavaScript, run in Node on the minute bars of the shims.

  python -B run_fmz.py --file page.md --run-dir out [--bars <folder>] [--markets BTCUSD,ETHUSD,XAUUSD] [--trades] [--equity]
      [--time-limit 240] [--grain 60]

--file is a page of the platform's public strategy collection (name, table of arguments, source in a fence) or a bare .js.
js/fmz.js holds the functions the program finds, js/host.js the walls around it. The program runs from the first bar to the
last; what passes in its Sleep() is the time of the bars.

[PAGE-ARGUMENTS] the defaults of the page's table and of the backtest comment at the top of the source become its global
variables. A value the page lacks is chosen by the argument's name and listed in "asked".
[WHICH-EXCHANGE] a program that speaks of contracts gets a futures exchange (the one it names), another one a spot exchange;
one that indexes exchanges[1] gets a second one on another coin.
[COARSER] a run that does not reach the last bar within --time-limit starts again with longer steps between two looks at the
market ("grain" in seconds).
[WITH-STOCK] a spot program that trades nothing runs once more with half of its money in the coin ("mode"); only what it trades
counts, not the coins it began with.

Costs are not part of the result: fee 0 in every row of trade_list."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.jsrun import call, columns, epoch_ms  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

MONEY = 1e6      # js/fmz.js
COINS = ("BTCUSD", "ETHUSD", "LTCUSD", "XRPUSD")
PERIOD = {"m": 60, "h": 3600, "d": 86400, "w": 604800}
FENCE = re.compile(r"``` ?(?:javascript|js)[^\n]*\n(.*?)```", re.S | re.I)
WHOLE = re.compile(r"^> Source \((?:javascript|python)\)\s+(``` ?(?:javascript|js|python|py)[^\n]*\n(.*?)^```)[ \t]*$(?=\s*(?:^> Detail|\Z))", re.S | re.I | re.M)


def number(text: str):
    text = text.strip()
    if text in ("true", "false"):
        return text == "true"
    try:
        v = float(text)
    except ValueError:
        return None
    return int(v) if v.is_integer() and "e" not in text.lower() else v


def page(text: str, fence=FENCE) -> tuple:
    """(source, {argument: default}, {head of the backtest}) of a page. [WHOLE-SOURCE] the program below the page's own heading may hold
    fences itself. [ARGUMENT-TYPE] a fourth column names the kind of a value: then the table holds it as it is"""
    whole = WHOLE.search(text)
    found = [whole[2]] if whole and fence.match(whole[1]) else fence.findall(text)
    code = "\n".join(found) if found else text
    args = {}
    at = text.find("> Strategy Arguments")
    if found and at >= 0:
        for line in text[at:text.find("> Source", at)].splitlines():
            cells = line.split("|")
            if len(cells) < 4 or not re.fullmatch(r"[^\W\d][\w$]*", cells[1].strip()) or cells[1] in ("Argument", "Button"):
                continue
            name, value, about = cells[1].strip(), cells[2], cells[3]
            if len(cells) > 5 and cells[4] in ("string", "number", "boolean"):
                args[name] = value.replace("&#124;", "|") if cells[4] == "string" else number(value) or (False if cells[4] == "boolean" else 0)
                continue
            if value == "__button__":
                continue
            v = number(value)
            if v is not None:
                args[name] = v
            elif value and value.strip() != about.strip() and value.isascii():      # else the table lost the default
                args[name] = value.replace("\\_", "_")
    head = {}
    m = re.search(r"(?:/\*|'''|\"\"\")backtest(.*?)(?:\*/|'''|\"\"\")", code, re.S)
    if m:
        for key, value in re.findall(r"^\s*(\w+)\s*:\s*(.+?)\s*$", m[1], re.M):
            head[key] = value
        for key in ("exchanges", "args"):
            try:
                head[key] = json.loads(head[key])
            except (KeyError, ValueError):
                head.pop(key, None)
        for pair in head.get("args") or []:
            if isinstance(pair, list) and len(pair) >= 2:
                args[pair[0]] = pair[1]
    return code, args, head


def seconds_of(text) -> int:
    m = re.fullmatch(r"(\d+)([mhdw])", str(text or ""))
    return int(m[1]) * PERIOD[m[2]] if m else 3600


def exchanges(code: str, head: dict) -> list:
    """[WHICH-EXCHANGE] the names of the exchanges the program is given"""
    bare = re.sub(r"/\*.*?\*/|(?<![:\"'])//[^\n]*", "", code, flags=re.S)
    named = [e.get("eid", "") for e in head.get("exchanges") or [] if isinstance(e, dict)]
    futures = re.findall(r"Futures_\w+", bare)
    if named and named[0]:
        first = named[0]
    elif futures:
        first = max(sorted(set(futures)), key=futures.count)
    elif "$.CTA(" in bare:
        first = "Futures_CTP"
    elif re.search(r"SetContractType|[$][.](Open|Cover)(Long|Short)|SetDirection|GetPosition\b", bare):
        first = "Futures_OKCoin" if re.search(r"quarter|this_week|next_week|XBTUSD", bare) else "Futures_Binance"
    else:
        first = "Binance"
    n = max([int(x) + 1 for x in re.findall(r"exchanges\[(\d)\]", bare)] + [int(x) for x in re.findall(r"(?:exchanges\.length|len\(exchanges\))\s*(?:!==?|<)\s*(\d)", bare)] + [1])
    return (named if len(named) >= n else [first] * n)[:4] or [first]


def account(fills: dict, end_ms, closes: dict) -> np.ndarray:
    """gain of the trades at the end of every bar, all markets together"""
    out = np.zeros(len(end_ms))
    for market, rows in fills.items():
        t = np.array([r[0] for r in rows], float) * 1000
        u, cash = np.cumsum([r[1] for r in rows]), np.cumsum([-r[1] * r[2] for r in rows])
        k = np.searchsorted(t, end_ms, "right")
        ends, close = closes[market]
        px = close[np.clip(np.searchsorted(ends, end_ms, "right") - 1, 0, len(close) - 1)]
        out += np.where(k > 0, np.concatenate([[0.0], cash])[k] + np.concatenate([[0.0], u])[k] * px, 0.0)
    return out


def entry(name: str, market: str, mode: str, orders: list, closes: dict, trades: bool, equity: bool) -> dict:
    """the entry of a run in result.json: orders = [epoch ms, market, signed units, price]"""
    fills, rows, left = {}, [], {}
    for t, m, u, px in orders:
        fills.setdefault(m, []).append((int(t // 1000), u, px, 0.0))
    for m, f in fills.items():
        some, rest = round_trips(m, f)
        rows += some
        if abs(rest) > 1e-9:
            left[m] = round(rest, 8)
    rows.sort(key=lambda q: q[1])
    q = {"class": name, "status": "ok", "symbol": market, "mode": mode, "trades": len(rows), "orders": len(orders), "net": round(sum(x[5] for x in rows), 6), "deposit": MONEY, "open_at_end": left}
    if fills:
        end_ms = closes[market][0]
        e = MONEY + account(fills, end_ms, closes)
        q["equity_dd"] = round(float(np.max(np.maximum.accumulate(np.maximum(e, MONEY)) - e)), 6)
        if equity:
            q["_equity"] = (pd.to_datetime(end_ms, unit="ms"), e)
    if trades:
        q["trade_list"] = rows
    return q


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default="BTCUSD,ETHUSD,XAUUSD,NAS100")
    ap.add_argument("--max-bars", type=int, default=4_000_000, help="minutes of a run")
    ap.add_argument("--time-limit", type=float, default=240.0)
    ap.add_argument("--grain", type=int, default=60)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    file = Path(args.file).resolve()
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    code, given, head = page(text)
    names = exchanges(code, head)
    title = re.search(r"> Name\s+(.+)", text)
    out = {"file": str(file), "status": "error", "strategy": title[1].strip() if title else file.stem, "arguments": given, "exchanges": names}
    local, t0 = run_dir / "strategy.js", time.time()
    local.write_text(code, encoding="utf-8")
    several = len(names) > 1 or "SetCurrency" in code or "CreateOrder" in code
    have, laid, closes = BarSource(Path(args.bars), args.markets.split(',')[0]).available, {}, {}

    def lay(market):
        if market not in laid:
            bars = BarSource(Path(args.bars), market)
            laid[market] = columns(bars.frame(market, "1m").tail(args.max_bars)) | {"market": market, "step": 60000}
            hours = bars.frame(market, "1h")
            closes[market] = epoch_ms(hours) + 3_600_000, hours["close"].to_numpy(dtype=float)
        return laid[market]

    results = []
    for market in args.markets.split(","):
        markets = [market] + [m for m in COINS if m != market and several and m in have]
        job = {"platform": "fmz", "file": str(local), "path": file.name, "name": out["strategy"], "modules": {}, "arguments": given, "names": names, "charts": [lay(m) for m in markets], "symbols": markets,
               "period": seconds_of(head.get("period")), "leadDays": 30, "seconds": args.time_limit, "config": {}, "settings": {}}
        grain = args.grain
        for mode, stock in (("from money", 0.0), ("half in the coin", MONEY / 2)):
            r = None
            for _ in range(3):      # [COARSER]
                host = call(job | {"grain": grain, "stock": stock}, run_dir, args.time_limit + 60, out)
                r = (host.get("results") or [host])[0]
                if not r.get("limit"):
                    break
                done = (r["until"] - r["from"]) / max(r["until"] - r["from"], closes[market][0][-1] - r["from"])
                grain = int(min(max(grain * 1.5 / max(done, 1e-3), grain * 2), 14400) // 60 * 60)
            if host.get("status") == "no_strategy" or r.get("error") or r.get("fills") or names[0].startswith("Futures_"):
                break
        if host.get("status") == "no_strategy":
            break
        if r.get("error"):
            results.append({"class": out["strategy"], "status": "error", "symbol": market, "error": r["error"]})
            continue
        q = entry(out["strategy"], market, mode, r["fills"], closes, args.trades, args.equity)
        q |= {"grain": grain, "steps": r["steps"], "ended": r["why"], "until": str(pd.Timestamp(int(r["until"]), unit="ms"))}
        q |= {k: r[k] for k in ("asked", "refused", "foreign", "lines") if r.get(k)}
        if r.get("failed"):
            q["error" if not q["trades"] else "stopped_by"] = r["failed"]
            if not q["trades"]:
                q["status"] = "error"
        results.append(q)
    local.unlink(missing_ok=True)
    if results:
        out.update(results=results, status="ok" if any(r["status"] == "ok" for r in results) else "error")
        if out["status"] == "error":
            out["error"] = results[0]["error"]
    else:
        out["status"] = "no_strategy"
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
