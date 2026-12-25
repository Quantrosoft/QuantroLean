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
"""Write the corpus bars as a Lean data folder, for tools/LeanCorpus (the Lean algorithms of the bot corpus).

    python -I lean_bars.py --out <lean data folder> [--bars <corpus bars folder>] [--lean-data <repo data folder>]
                           [--equity-days] [--fx-days] [--add <folder> [--procs 4]] [--share-list [--dollars <csv>] [--funds <file>]]
                           [--earlier <folder> --from <YYYY-MM-DD> [--procs 4]]

run_lean.py reads the Lean data folder from %LOCALAPPDATA%/Quantrosoft/BotCorpus/lean_data unless told otherwise.

From the corpus bars (`src/Shims/Python/quantrolean_shims/bars.py`: 1-minute base, UTC open times) it writes, in Lean's
own file layout and number formats, minute files per day and one hour and one daily file per ticker:

| Lean ticker | security type / market | from | prices |
|---|---|---|---|
| spy, qqq | equity / usa (trade bars, exchange time America/New_York) | US500, NAS100 | divided by a power of ten into 50 - 1000, as Lean's deci-cent integers |
| eurusd, gbpusd | forex / oanda (quote bars, UTC) | EURUSD, GBPUSD | as they are, bid = ask |
| btcusd, ethusd | crypto / coinbase (trade and quote bars, UTC) | BTCUSD, ETHUSD | as they are, bid = ask |
| xauusd, spx500usd, nas100usd | cfd / oanda (quote bars, UTC) | XAUUSD, US500, NAS100 | as they are, bid = ask |

[EQUITY-DAYS] The hour and daily files of the equities hold the minutes of the exchange's regular session only (09:30 -
16:00 New York, early closes and holidays of the market-hours database), a day stamped with its New York date, as Lean's
own equity data. Until 24.12.2026 they came from the corpus' UTC-day bars: in New York time such a bar starts at 19:00 or
20:00 of the evening before and got that evening's date, so an algorithm that mixed daily and minute data saw the close of
the day it was trading in, and Lean dropped the bars stamped on a Saturday or Sunday. --equity-days rewrites only these
files in a folder that exists.

[NY-DAYS] The daily files of forex and cfd hold the corpus' daily bars. These follow the trading day of the market: it changes
at 17:00 New York (gold and the indices 18:00), so there are five a week, the Sunday evening is part of Monday, and a bar
carries 00:00 UTC of its trading day. Lean hands it over at 00:00 UTC of the next date, two or three hours after its close.
Until 24.12.2026 the corpus cut them at 00:00 UTC (six a week, one of them two hours of a Sunday). --fx-days rewrites only
these files in a folder that exists.

[ADD-MARKETS] --add writes further markets into a folder that exists: every symbol of another bars folder (the same npz files)
whose <symbol>_1m.csv.json names its place in Lean ("lean": "equity/usa/aapl", "forex/oanda/usdjpy", "crypto/coinbase/solusd",
"cfd/oanda/wticousd", several places with commas), at its own prices. A ticker that is there already is left alone.
corpus_manifest.json names all of them; run_lean.py puts the names of the traded ones into its result ("corpus").

[EARLIER-DAYS] --earlier puts the days from --from on that lie before a ticker's first one in front of it, from a bars folder with the
same symbols and older bars on the same price basis: minute files of these days, and their rows ahead of the ones in the hour and
daily files. A run that starts where the folder began then finds a history (an average of 200 days, a year of returns).

[SHARE-LIST] --share-list writes the list of all shares of a day that an algorithm chooses its universe from (Lean's
equity/usa/fundamental/coarse/<YYYYMMDD>.csv: identifier, ticker, close, volume, dollar volume, company or not, price and split
factor 1) from the daily files of the folder; Lean hands the list of a day over at the next midnight in New York. A company that
is in the folder under an old ticker too (META: fb) is listed once, under today's. spy and qqq are made from an index and carry its
tick count as volume: --dollars (ticker;date;dollars, date YYYY-MM-DD) names their real dollar volume, and the shares follow from it.
--funds names the exchange-traded funds of the folder (tickers, one a line): they stand in the list without company figures, as in Lean's.
The list knows the shares of the folder only - some 490 large companies of today, not the 8000 listed ones - and no company figures.

The market-hours and symbol-properties databases are copied from the repository's `data` folder (put there by
tools/SampleData). A Lean algorithm that adds another ticker of these types gets the bars of the type's corpus ticker
(LeanCorpus' data provider), so every algorithm of the corpus has prices; the run reports the substitution."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src" / "Shims" / "Python"))

from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402

# (type, market, ticker, corpus symbol, kind) - kind: trade (equity), quote (forex, cfd), both (crypto)
TICKERS = (("equity", "usa", "spy", "US500", "trade"), ("equity", "usa", "qqq", "NAS100", "trade"),
           ("forex", "oanda", "eurusd", "EURUSD", "quote"), ("forex", "oanda", "gbpusd", "GBPUSD", "quote"),
           ("crypto", "coinbase", "btcusd", "BTCUSD", "both"), ("crypto", "coinbase", "ethusd", "ETHUSD", "both"),
           ("cfd", "oanda", "xauusd", "XAUUSD", "quote"), ("cfd", "oanda", "spx500usd", "US500", "quote"),
           ("cfd", "oanda", "nas100usd", "NAS100", "quote"))
KINDS = {"equity": "trade", "forex": "quote", "crypto": "both", "cfd": "quote"}
ZONE = {"equity": "America/New_York", "forex": "UTC", "crypto": "UTC", "cfd": "UTC"}


def equity_scale(first_price: float) -> float:
    scale = 1.0
    while first_price / scale >= 1000.0:
        scale *= 10.0
    return scale


def num(v: float) -> str:
    return np.format_float_positional(float(v), trim="-", precision=10)


def lines(frame: pd.DataFrame, typ: str, kind: str, stamp) -> list[str]:
    """one CSV line per bar; stamp(t) formats the time column"""
    out = []
    o, h, lo, c, v = (frame[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
    for i, t in enumerate(frame.index):
        if typ == "equity":
            out.append(f"{stamp(t)},{round(o[i] * 10000)},{round(h[i] * 10000)},{round(lo[i] * 10000)},"
                       f"{round(c[i] * 10000)},{int(v[i])}")
        elif kind == "trade":
            out.append(f"{stamp(t)},{num(o[i])},{num(h[i])},{num(lo[i])},{num(c[i])},{num(v[i])}")
        else:  # quote: bid OHLC, last bid size, ask OHLC, last ask size
            q = f"{num(o[i])},{num(h[i])},{num(lo[i])},{num(c[i])}"
            out.append(f"{stamp(t)},{q},0,{q},0")
    return out


def write_zip(path: Path, entry: str, rows: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(entry, "\n".join(rows) + "\n")
    os.replace(tmp, path)


def local_frame(bars: BarSource, sym: str, tf: str, zone: str, scale: float) -> pd.DataFrame:
    df = bars.frame(sym, tf)
    idx = pd.DatetimeIndex(pd.to_datetime(df["date"], utc=True)).tz_convert(zone).tz_localize(None)
    out = pd.DataFrame({k: df[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume")}, index=idx)
    for k in ("open", "high", "low", "close"):
        out[k] = out[k] / scale
    return out


def regular_session(minute: pd.DataFrame, out: Path) -> pd.DataFrame:
    """[EQUITY-DAYS] the minutes of the US equity market's regular session (index = New York time)"""
    entry = json.loads((out / "market-hours" / "market-hours-database.json").read_text(encoding="utf-8"))["entries"]["Equity-usa-[*]"]
    span = {}
    for n, name in enumerate(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")):
        for part in entry.get(name) or []:
            if part["state"] == "market":
                span[n] = pd.Timedelta(part["start"]), pd.Timedelta(part["end"])
    holidays = {pd.Timestamp(d) for d in entry["holidays"]}
    early = {pd.Timestamp(d): pd.Timedelta(t) for d, t in (entry.get("earlyCloses") or {}).items()}
    day = minute.index.normalize()
    start, end = {}, {}
    for d in day.unique():
        a, b = span.get(d.weekday(), (None, None))
        if a is not None and d not in holidays:
            start[d], end[d] = d + a, d + early.get(d, b)
    never = pd.Timestamp.max
    first = pd.DatetimeIndex([start.get(d, never) for d in day.unique()])[day.unique().get_indexer(day)]
    last = pd.DatetimeIndex([end.get(d, never) for d in day.unique()])[day.unique().get_indexer(day)]
    return minute[(minute.index >= first) & (minute.index < last)]


def write_ticker(out: Path, bars: BarSource, typ: str, market: str, ticker: str, sym: str, kind: str,
                 only: str = "", scale: float = 0.0, span: tuple = ()) -> dict:
    zone = ZONE[typ]
    first = float(bars.frame(sym, "1d")["close"].iloc[0])
    scale = scale or (equity_scale(first) if typ == "equity" else 1.0)
    kinds = ("trade", "quote") if kind == "both" else (kind,)
    if only == "fx-days":       # [NY-DAYS]
        rows = lines(local_frame(bars, sym, "1d", zone, scale), typ, "quote", lambda t: f"{t:%Y%m%d %H:%M}")
        write_zip(out / typ / market / "daily" / f"{ticker}.zip", f"{ticker}.csv", rows)
        return {"ticker": ticker, "days": len(rows)}
    minute = local_frame(bars, sym, "1m", zone, scale)
    if span:                    # [EARLIER-DAYS] from the first day to the one before the second
        minute = minute[(minute.index >= span[0]) & (minute.index < span[1])]
        if minute.empty:
            return {}
    days = 0
    for day, frame in minute.groupby(minute.index.normalize()) if only != "equity-days" else ():
        ms = lambda t, d=day: str(int((t - d).total_seconds() * 1000))  # noqa: E731
        for k in kinds:
            write_zip(out / typ / market / "minute" / ticker / f"{day:%Y%m%d}_{k}.zip",
                      f"{day:%Y%m%d}_{ticker}_minute_{k}.csv", lines(frame, typ, k, ms))
        days += 1
    for res, tf in (("hour", "1h"), ("daily", "1d")):
        if typ == "equity":     # [EQUITY-DAYS]
            frame = regular_session(minute, out)
            frame = frame.groupby(frame.index.floor("h" if res == "hour" else "D")).agg(
                {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        else:                   # UTC markets: the corpus' own hours and days [NY-DAYS]
            frame = local_frame(bars, sym, tf, zone, scale)
        stamp = lambda t: f"{t:%Y%m%d %H:%M}"  # noqa: E731
        for k in kinds:
            path = out / typ / market / res / (f"{ticker}_{k}.zip" if typ == "crypto" else f"{ticker}.zip")
            old = []
            if span:            # [EARLIER-DAYS] the rows that are there stay behind the new ones
                with zipfile.ZipFile(path) as z:
                    old = z.read(z.namelist()[0]).decode("ascii").splitlines()
                stamps = np.array([stamp(t) for t in frame.index])
                frame = frame[(frame.index >= span[0]) & (stamps < old[0].split(",")[0])]
            write_zip(path, f"{ticker}.csv", lines(frame, typ, k, stamp) + old)
    return {"type": typ, "market": market, "ticker": ticker, "from": sym, "scale": scale, "minute_days": days,
            "first": str(minute.index[0]), "last": str(minute.index[-1]), "zone": zone}


def add_one(job: tuple) -> dict:
    out, folder, sym, place = job
    typ, market, ticker = place.split("/")
    return write_ticker(Path(out), BarSource(Path(folder), sym), typ, market, ticker, sym, KINDS[typ], scale=1.0)


def earlier_one(job: tuple) -> dict:
    out, folder, start, m = job
    return write_ticker(Path(out), BarSource(Path(folder), m["from"]), m["type"], m["market"], m["ticker"], m["from"], KINDS[m["type"]],
                        scale=m["scale"], span=(pd.Timestamp(start), pd.Timestamp(m["first"]).normalize()))


def earlier_days(out: Path, folder: Path, start: str, procs: int) -> None:
    """[EARLIER-DAYS]"""
    listed = out / "corpus_manifest.json"
    manifest = json.loads(listed.read_text(encoding="utf-8"))
    todo = [m for m in manifest if m["first"][:10] > start and (folder / f"{m['from']}_1m.npz").exists()]
    done = 0
    with ProcessPoolExecutor(procs) as pool:
        for m, new in zip(todo, pool.map(earlier_one, [(str(out), str(folder), start, m) for m in todo])):
            if not new:
                continue
            print(f"{m['type']}/{m['market']}/{m['ticker']}: {new['minute_days']} earlier days, {new['first']} .. {new['last']}", flush=True)
            m["minute_days"] += new["minute_days"]
            m["first"] = new["first"]
            done += 1
            tmp = listed.with_suffix(".tmp")
            tmp.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
            os.replace(tmp, listed)
    print(f"{done} of {len(manifest)} markets got earlier days")


def add_markets(out: Path, folder: Path, procs: int) -> None:
    """[ADD-MARKETS]"""
    listed = out / "corpus_manifest.json"
    manifest = json.loads(listed.read_text(encoding="utf-8"))
    have = {(m["type"], m["market"], m["ticker"]) for m in manifest}
    jobs = []
    for p in sorted(folder.glob("*_1m.csv.json")):
        side = json.loads(p.read_text(encoding="utf-8"))
        for place in (side.get("lean") or "").split(","):
            if place and tuple(place.split("/")) not in have:
                jobs.append((str(out), str(folder), side["symbol"], place))
    with ProcessPoolExecutor(procs) as pool:
        for m in pool.map(add_one, jobs):
            manifest.append(m)
            print(f"{m['type']}/{m['market']}/{m['ticker']} from {m['from']}: {m['minute_days']} days", flush=True)
            tmp = listed.with_suffix(".tmp")
            tmp.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
            os.replace(tmp, listed)
    print(f"{len(jobs)} markets added, the folder holds {len(manifest)}")


def share_list(out: Path, dollars: str | None, funds: str | None = None) -> None:
    """[SHARE-LIST]"""
    real = {}
    no_company = {"US500", "NAS100"} | (set(Path(funds).read_text(encoding="utf-8").split()) if funds else set())
    if dollars:
        with open(dollars, encoding="utf-8") as f:
            next(f)
            for row in f:
                ticker, day, value = row.rstrip("\n").split(";")
                real[ticker, day.replace("-", "")] = float(value)
    index = {t for t, _ in real}
    listed = [m for m in json.loads((out / "corpus_manifest.json").read_text(encoding="utf-8")) if m["type"] == "equity"]
    names = {m["ticker"] for m in listed}
    days = {}
    for m in sorted(listed, key=lambda m: m["ticker"]):
        ticker, own = m["ticker"], m["from"].lower()
        if ticker != own and own in names:      # an old ticker beside today's
            continue
        company = m["from"] not in no_company
        with zipfile.ZipFile(out / "equity" / "usa" / "daily" / f"{ticker}.zip") as z:
            rows = z.read(z.namelist()[0]).decode("ascii").splitlines()
        money = 0.0
        for row in rows:
            stamp, _, _, _, close, volume = row.split(",")
            day, price, shares = stamp[:8], int(close) / 10000, float(volume)
            money = real.get((ticker, day), money if ticker in index else price * shares)    # a day the csv lacks: the day before
            days.setdefault(day, []).append(f"{ticker.upper()} 2T,{ticker.upper()},{num(price)},{round(money / price)},{round(money)},{company},1,1")
    folder = out / "equity" / "usa" / "fundamental" / "coarse"
    folder.mkdir(parents=True, exist_ok=True)
    for day, rows in days.items():
        tmp = folder / f"{day}.csv.tmp"
        tmp.write_text("\n".join(rows) + "\n", encoding="ascii")
        os.replace(tmp, folder / f"{day}.csv")
    print(f"share list: {len(days)} days {min(days)} - {max(days)}, {min(map(len, days.values()))} to {max(map(len, days.values()))} shares a day")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--lean-data", default=str(REPO / "data"))
    ap.add_argument("--equity-days", action="store_true", help="only the hour and daily files of the equities [EQUITY-DAYS]")
    ap.add_argument("--fx-days", action="store_true", help="only the daily files of forex and cfd [NY-DAYS]")
    ap.add_argument("--add", help="a bars folder whose markets are written into the existing folder [ADD-MARKETS]")
    ap.add_argument("--earlier", help="a bars folder whose older days go in front of the existing ones [EARLIER-DAYS]")
    ap.add_argument("--from", dest="start", help="first day of --earlier (YYYY-MM-DD)")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--share-list", action="store_true", help="the daily list of all shares from the daily files [SHARE-LIST]")
    ap.add_argument("--dollars", help="real dollar volumes of the index tickers for --share-list (ticker;date;dollars)")
    ap.add_argument("--funds", help="tickers of the exchange-traded funds for --share-list, one a line")
    args = ap.parse_args()
    out = Path(args.out)
    if args.add:
        add_markets(out, Path(args.add), args.procs)
        return
    if args.earlier:
        if not args.start:
            sys.exit("--earlier needs --from <YYYY-MM-DD>")
        earlier_days(out, Path(args.earlier), args.start, args.procs)
        return
    if args.share_list:
        share_list(out, args.dollars, args.funds)
        return
    if args.equity_days or args.fx_days:
        bars = BarSource(Path(args.bars), "US500")
        for t in TICKERS:
            if t[0] == "equity" and args.equity_days:
                write_ticker(out, bars, *t, only="equity-days")
                print("hour and daily files of", t[2], "written")
            elif t[0] in ("forex", "cfd") and args.fx_days:
                print("daily file of", t[2], "written:", write_ticker(out, bars, *t, only="fx-days")["days"], "days")
        return
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("market-hours", "symbol-properties"):
        src = Path(args.lean_data) / sub
        if not src.is_dir():
            sys.exit(f"{src} is missing: run tools/SampleData first (docs/TESTING.md step 2)")
        shutil.copytree(src, out / sub, dirs_exist_ok=True)
    bars = BarSource(Path(args.bars), "US500")
    manifest = [write_ticker(out, bars, *t) for t in TICKERS]
    for m in manifest:
        print(f"{m['type']}/{m['market']}/{m['ticker']} from {m['from']} (/ {m['scale']:g}): {m['minute_days']} days "
              f"{m['first']} .. {m['last']} ({m['zone']})")
    (out / "corpus_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
