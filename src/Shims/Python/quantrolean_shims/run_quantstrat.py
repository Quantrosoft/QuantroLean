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
"""Worker: one R script that describes a strategy for quantstrat, read by rlang.py and worked out by quantstrat.py.

  python -B run_quantstrat.py --file X.R --run-dir out [--bars <folder>] [--markets NAS100,XAUUSD] [--timeframes 1d,1h]
      [--data <folder>] [--trades] [--equity] [--time-limit 240]

No R is needed and none is started: the script is interpreted, and only its words for prices, strategies and arithmetic exist.

[OWN-MARKETS] The first run gives the script the markets it asks for by name (getSymbols, load, read.csv), as far as their bars are
in the folder, by day unless the script speaks of minutes or hours. A script that names none, or only ones without bars, gets the
first of --markets.
[CHARTS] Every pair of --markets and --timeframes is one more run of a script that trades one market: whatever name it asks for, it
gets that market.
[ALL-BARS] A script gets all bars of the folder, not the years it asks its source for; a range of dates it cuts out of them that
holds none is ignored ("outside").

[R-FILES] --data is a folder with bots/<sha256>.json {"files": {path: blob}, "before": [path], "functions": [path]} and blobs/<xx>/<blob>: the
files of the script's repository. "before" is run first, source() finds the others by name, and a function nobody has defined is looked
for in "functions", the packages it loads.

Documents with R in them (Sweave, R Markdown, notebooks) are read chunk by chunk. A statement that ends in an error is skipped, as at
a console, and counted ("skipped"). Costs are not part of the result (fee 0). A portfolio is one result; every trade_list row is
scaled so that the portfolio's middle fill is worth the deposit: entry, exit, units, entry price, exit price, gross, market, side,
fee, number."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims import quantstrat, rlang, rlibrary  # noqa: E402
from quantrolean_shims.bars import BASE_TF_S, COINS, BarSource, default_folder, market_name, tf_seconds  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.pricefiles import _written, market_in  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402

SIZE = 10000.0
MINUTES = re.compile(r"to\.minutes(\d+)|\b(\d+)[ ._-]?min(?:ute)?s?\b|period\s*=\s*[\"']minutes[\"']\s*,\s*k\s*=\s*(\d+)", re.I)


def script_of(text: str) -> str:
    """the R of a document"""
    if re.search(r"(?m)^<<.*>>=", text):
        return "\n".join(re.findall(r"(?ms)^<<[^\n]*>>=[^\n]*\n(.*?)^@", text))
    if re.search(r"(?m)^\s*```\s*\{\s*[rR]\b", text):
        return "\n".join(re.findall(r"(?ms)^\s*```\s*\{\s*[rR]\b[^\n]*\n(.*?)^\s*```", text))
    if text.lstrip()[:1] == "{" and '"cells"' in text:
        try:
            return "\n".join("".join(c.get("source") or []) for c in json.loads(text)["cells"] if c.get("cell_type") == "code")
        except (ValueError, KeyError, TypeError):
            pass
    if re.match(r"\s*(%[^\n]*\n\s*)*\\(name|docType|documentclass)\{", text):     # a manual page, a text without R
        return ""
    try:
        rlang.tokens(text)
    except rlang.RError:        # pasted from a page that sets its quotes
        for a, b in zip("\u2018\u2019\u201c\u201d", "''\"\""):
            text = text.replace(a, b)
    return text


class Prices:
    """the bars of one run under the names a script uses for them"""

    def __init__(self, bars: BarSource, main: str, tf: str, one: bool, most: int):
        self.source, self.main, self.tf, self.one, self.most = bars, main, tf, one, most
        self.asked, self.used, self.absent = [], {}, []

    def market(self, name):
        n = name.strip()
        found = market_name(n.split(":")[-1], self.source.available) or market_name(quantstrat.clean(n), self.source.available)
        if found is None:
            m = re.match(r"^(?:[A-Z]+/)?([A-Z]{1,3})\d?(?:_|$)", n)       # CHRIS/CME_ES1
            found = market_in(_written(n), self.source.available) if m or "/" in n else None
        return found

    def bars(self, name):
        if name not in self.asked:
            self.asked.append(name)
        if self.one:
            if quantstrat.clean(name) != quantstrat.clean(self.asked[0]):
                return None
            sym = self.main
        else:
            sym = self.market(name)
            if sym is None:
                self.absent.append(name)
                return None
        self.used[quantstrat.clean(name)] = sym
        d = self.source.frame(sym, self.tf)
        d = d.iloc[-self.most:]
        t = d["date"].dt.tz_localize(None).to_numpy("datetime64[s]").astype(np.int64)
        return t, d[["open", "high", "low", "close", "volume"]].to_numpy(float)

    def market_of(self, name):
        """[ITS-MARKET] the market behind a series of the portfolio. A script may call the series it loaded by a name of its own (EURUSD <- to.weekly(DEXUSEU)); its
        own name for it says nothing about the market when the pass lays another one under it, or when all it loaded is one market"""
        seen = set(self.used.values())
        return self.main if self.one else self.used.get(name) or (seen.pop() if len(seen) == 1 else name)

    def named(self, written):
        """the name of the market a file or a data set is called after"""
        if not written:
            return None
        words = _written(written)
        if self.one:
            return words.split(" ")[0] or None
        m = market_in(words, self.source.available) or next((q for q in (market_name(w, self.source.available) for w in words.split()) if q), None)
        return m


def files_of(args) -> tuple:
    """[R-FILES] ({path: text}, run first, functions)"""
    f = args.data and args.data / "bots" / (args.file.stem + ".json")
    if not f or not f.exists():
        return {}, [], []
    bot = json.loads(f.read_text(encoding="utf-8"))
    got = {p: (args.data / "blobs" / b[:2] / b).read_text(encoding="utf-8", errors="replace") for p, b in (bot.get("files") or {}).items() if p.lower().endswith(".r")}
    return got, bot.get("before") or [], bot.get("functions") or []


def run(text, prices, limit, files=({}, [], [])):
    """the script once with these prices"""
    r = rlang.Interp()
    r.limit = limit
    r.files = {p: q for p, q in files[0].items() if p not in files[1]}
    for p in files[2]:
        r.lend(files[0].get(p, ""))
    del rlang.OUTSIDE[:]
    w = quantstrat.World(prices, r)
    stopped = None
    try:
        for p in files[1]:
            r.run(files[0].get(p, ""))
        del r.skipped[:]
        r.run(text)
        quantstrat.finish(r)
        if (w.loaded or not prices.asked) and not any(b.fills for q in w.runs for b in q["books"].values()):
            quantstrat.uncalled(r)
            quantstrat.finish(r)
    except rlang.RError as e:
        if not getattr(e, "ql_final", False):
            raise
        stopped = str(e)
    return r, w, stopped


def result(q, w, prices, tf, args) -> dict:
    """one portfolio as the other workers write a run"""
    books = {s: b for s, b in q["books"].items() if b.times is not None}
    markets = [prices.market_of(s) for s in books]
    out = {"class": f"{q['strategy']}/{q['portfolio']}"[:80], "status": "ok", "symbol": markets[0] if len(markets) == 1 else f"{len(markets)} markets", "timeframe": tf, "orders": q["orders"], "signals": q.get("signals", 0), "deposit": SIZE,
           "bars": max((len(b.times) for b in books.values()), default=0)}
    if len(markets) > 1:
        out["markets"] = markets
    out |= {k: q[k] for k in ("applied_here", "booked") if q.get(k)}
    middle = [abs(f[1]) * f[2] for b in books.values() for f in b.fills]
    if not middle:
        return out | {"trades": 0}
    units = SIZE / float(np.median(middle))
    rows, left, total = [], 0, None
    for s, b in books.items():
        if not b.fills:
            continue
        t = b.times.astype(float)
        step = np.median(np.diff(t)) if len(t) > 1 else 86400.0
        end = np.append(np.minimum(t[1:], t[:-1] + step), t[-1] + step) - 1
        one, still = round_trips(prices.market_of(s), [(t[i] if opened else end[i], u * units, p) for i, u, p, opened, _ in b.fills])
        rows += one
        left += still if isinstance(still, (int, float)) else 1
        moved = np.zeros(len(t))
        cash = np.zeros(len(t))
        for i, u, p, _, _ in b.fills:
            moved[i] += u * units
            cash[i] -= u * units * p
        e = np.cumsum(cash) + np.cumsum(moved) * b.close
        total = (b.times, e) if total is None else both(total, (b.times, e))
    rows.sort(key=lambda x: str(x[0]))
    e = SIZE + total[1]
    out |= {"trades": len(rows), "net": round(sum(x[5] for x in rows), 6), "open_at_end": left, "equity_dd": round(float(np.max(np.maximum.accumulate(np.maximum(e, SIZE)) - e)), 6)}
    if args.equity:
        import pandas as pd
        out["_equity"] = (pd.to_datetime(total[0], unit="s"), e)
    if args.trades:
        out["trade_list"] = rows
    return out


def both(a, b):
    """the sum of two equity lines, each held between its bars"""
    t = np.union1d(a[0], b[0])
    v = 0.0
    for x, y in (a, b):
        i = np.searchsorted(x, t, "right") - 1
        v = v + np.where(i >= 0, y[np.maximum(i, 0)], 0.0)
    return t, v


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True, type=lambda x: Path(os.path.abspath(x)))
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--data", type=Path)
    ap.add_argument("--markets", default="US500,NAS100,XAUUSD,EURUSD,BTCUSD")
    ap.add_argument("--timeframes", default="1d,1h")
    ap.add_argument("--max-bars", type=int, default=60000, help="bars of each market")
    ap.add_argument("--time-limit", type=float, default=240.0, help="seconds after which no further run begins")
    ap.add_argument("--no-charts", action="store_true", help="only the markets the script asks for")
    ap.add_argument("--other-future", type=int, default=None)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    args = ap.parse_args()
    run_dir, t0, begin = Path(os.path.abspath(args.run_dir)), time.time(), spent()
    run_dir.mkdir(parents=True, exist_ok=True)
    out = {"file": str(args.file), "status": "error"}
    BarSource.other_future = args.other_future
    markets, results, late = args.markets.split(","), [], []
    try:
        text = script_of(args.file.read_text(encoding="utf-8", errors="replace"))
        bars, files = BarSource(Path(args.bars), markets[0]), files_of(args)
        said = MINUTES.search(re.sub(r"(?m)#.*$", "", text))
        n = int(next((q for q in said.groups() if q), 0)) if said else 0
        own = f"{n}m" if 0 < n < 60 else f"{n // 60}h" if n and n % 60 == 0 else "1d"
        own = own if tf_seconds(own) >= 300 else "5m"
        names, plan = None, [(None, own)] + ([] if args.no_charts else [(m, tf) for tf in args.timeframes.split(",") for m in markets])
        for m, tf in plan:
            if spent() - begin > args.time_limit:
                late.append(f"{m} {tf}")
                continue
            if m is not None and (m not in bars.available or not any((bars.folder / f"{m}_{x}.npz").exists() for x in BASE_TF_S if tf_seconds(tf) % BASE_TF_S[x] == 0)):
                continue
            prices = Prices(bars, m or markets[0], tf, m is not None, args.max_bars)
            rlibrary.NOW[0] = float(bars.frame(m or markets[0], "1d")["date"].iloc[-1].timestamp()) + 86400
            r, w, stopped = run(text, prices, begin + args.time_limit * 1.5, files)
            if m is None:
                names = prices.asked
                if not prices.used and names:       # [OWN-MARKETS] none of its markets is here
                    prices = Prices(bars, markets[0], tf, True, args.max_bars)
                    r, w, stopped = run(text, prices, begin + args.time_limit * 1.5, files)
                    out["substituted"] = names[:20]
                out |= {k: v for k, v in (("skipped", [f"{a}: {b}"[:200] for a, b in r.skipped[:12]]), ("skipped_count", len(r.skipped)), ("missing", dict(sorted(r.missing.items(), key=lambda q: -q[1])[:12])), ("absent", prices.absent[:40]),
                                          ("asked", names[:60]), ("strategies", len(w.strategies))) if v}
                if len({quantstrat.clean(q) for q in names}) > 1 or any(len(q["books"]) > 1 for q in w.runs):
                    plan[1:] = []
            for q in w.runs:
                one = result(q, w, prices, tf, args)
                one |= {k: v for k, v in (("errors", dict(sorted(w.errors.items(), key=lambda x: -x[1])[:5])), ("stricter", sorted(w.stricter)), ("outside", sorted(set(rlang.OUTSIDE))[:5]), ("time_limit", stopped)) if v}
                if m is None:
                    one["own"] = True
                results.append(one)
            if m is None and not w.runs:
                plan[1:] = []
                first = next(iter(w.errors), None) or (r.skipped[0][1] if r.skipped else None)
                out["status"] = "no_strategy" if not w.strategies else "error"
                out["error"] = {"type": "not_run", "msg": f"{stopped or first or 'nothing is applied'}"[:600]}
        if late:
            out["not_run"] = late
        if results:
            out["results"], out["status"] = results, "ok"
            out.pop("error", None)
        out["volume"] = bool(re.search(r"\bVo\s*\(|\bVolume\b|\bOBV\b|\bMFI\b|\bCMF\b|\bVWAP\b", re.sub(r"(?m)#.*$", "", text)))
        out["coins"] = [m for m in markets if m in COINS] or None
    except Exception as e:      # noqa: BLE001 - the result says what happened
        out["error"] = {"type": type(e).__name__, "msg": str(e)[:600]}
        if results:
            out["results"] = results
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
