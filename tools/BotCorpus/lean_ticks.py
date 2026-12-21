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
"""Write Lean tick files from the corpus minute bars of a Lean data folder, for tools/NinjaCorpus (NinjaTrader
strategies run on ticks there; the corpus has 1-minute bars).

    python -I lean_ticks.py --data <lean data folder> [--tickers spy,qqq] [--start 2025-12-01] [--end 2026-11-30]
                            [--futures mnq,nq,mes,es,mgc,gc,6e,6b,mbt,met [--bars <corpus bars folder>]]

<data> is the folder tools/BotCorpus/lean_bars.py writes (default %LOCALAPPDATA%/Quantrosoft/BotCorpus/lean_data).
For each equity ticker and day of its minute files in [start, end] it writes equity/usa/tick/<ticker>/<day>_trade.zip
and <day>_quote.zip in Lean's tick format: each minute bar becomes four trade ticks - open at the bar's first
millisecond, then low and high (an up bar: close >= open) or high and low (a down bar) at +20 s and +40 s, close at
the bar's last millisecond - so that the minute bars a NinjaScript strategy builds from them are the corpus bars
again (open, high, low, close; the volume split over the four ticks, the remainder on the close). Each trade tick
comes with a quote tick of the same time whose bid and ask are the trade price (the corpus minute bars are trade
bars: no spread). This is the bar path NinjaTrader's own backtest on minute bars assumes as well; what happens
inside a minute beyond it is not known from the data.

[FUTURE-TICKS] With --futures it writes the same four ticks a minute as the ticks of ONE dated futures contract per root,
future/<market>/tick/<root>/<UTC day>_trade.zip and _quote.zip, from the corpus 1-minute bars of the index, metal or
currency behind it (FUTURES below): the futures platform's strategies are written for a contract's price scale, tick
size and point value and for its night session, none of which a scaled equity bar has. Prices are put on the contract's
tick grid; tick size and point value come from the folder's symbol-properties file. The contract is the first quarterly
one that expires after --end (contract_expiry), so a window needs no roll; it is a price series, not that contract's
own history.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import os
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# [FUTURE-TICKS] futures root -> (Lean market, corpus symbol whose bars stand in for it)
FUTURES = {"mnq": ("cme", "NAS100"), "nq": ("cme", "NAS100"), "mes": ("cme", "US500"), "es": ("cme", "US500"),
           "mgc": ("comex", "XAUUSD"), "gc": ("comex", "XAUUSD"), "6e": ("cme", "EURUSD"), "6b": ("cme", "GBPUSD"),
           "mbt": ("cme", "BTCUSD"), "met": ("cme", "ETHUSD")}


def default_data() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Quantrosoft" / "BotCorpus" / "lean_data"


def ticks(rows: list[str]) -> tuple[list[str], list[str]]:
    """Trade and quote tick lines (Lean's equity tick csv) for the minute lines `ms,open,high,low,close,volume`."""
    trades, quotes = [], []
    for row in rows:
        ms, o, h, lo, c, v = (int(x) for x in row.split(","))
        path = (o, lo, h, c) if c >= o else (o, h, lo, c)
        quarter = v // 4
        sizes = (quarter, quarter, quarter, v - 3 * quarter)
        for at, price, size in zip((ms, ms + 20000, ms + 40000, ms + 59999), path, sizes):
            trades.append(f"{at},{price},{size},P,00000000,0")
            quotes.append(f"{at},{price},100,{price},100,P,1,0")
    return trades, quotes


def write_zip(path: Path, entry: str, rows: list[str]) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(entry, "\n".join(rows) + "\n")
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(buf.getvalue())
    os.replace(tmp, path)


def contract_expiry(end: dt.date) -> dt.date:
    """The third Friday of the first March, June, September or December that lies after `end`."""
    year, month = end.year, 3
    while True:
        first = dt.date(year, month, 1)
        friday = first + dt.timedelta(days=(4 - first.weekday()) % 7 + 14)
        if friday > end:
            return friday
        year, month = (year, month + 3) if month < 12 else (year + 1, 3)


def contract_spec(data: Path, root: str) -> tuple[float, float]:
    """(tick size, point value) of a futures root from the data folder's symbol-properties file."""
    market = FUTURES[root][0]
    with open(data / "symbol-properties" / "symbol-properties-database.csv", encoding="utf-8-sig", newline="") as f:
        hit = [r for r in csv.reader(f) if len(r) > 6 and (r[0], r[1].lower(), r[2]) == (market, root, "future")]
    if len(hit) != 1:
        raise SystemExit(f"{market} future {root}: {len(hit)} rows in the symbol-properties file, expected one")
    return float(hit[0][6]), float(hit[0][5])


def write_future(data: Path, bars_folder: str | None, root: str, start: dt.date, end: dt.date) -> None:
    """[FUTURE-TICKS] the tick files of one root over the UTC days start .. end"""
    sys.path.insert(0, str(HERE.parent.parent / "src" / "Shims" / "Python"))   # the repository
    sys.path.insert(0, str(HERE.parent))                                       # a snapshot with the shims beside it
    from quantrolean_shims.bars import BarSource, default_folder
    market, symbol = FUTURES[root]
    tick, _ = contract_spec(data, root)
    decimals = max(0, len(f"{tick:.10f}".rstrip("0").split(".")[1]))
    text = {}

    def price(v: float) -> str:
        k = round(v / tick)
        if k not in text:
            text[k] = f"{k * tick:.{decimals}f}"
        return text[k]

    frame = BarSource(bars_folder or str(default_folder()), symbol).frame(symbol, "1m")
    seconds = (frame["date"].astype("datetime64[ns, UTC]").astype("int64") // 10 ** 9).to_numpy()
    first = int(dt.datetime(start.year, start.month, start.day, tzinfo=dt.timezone.utc).timestamp())
    last = int(dt.datetime(end.year, end.month, end.day, tzinfo=dt.timezone.utc).timestamp()) + 86400
    keep = (seconds >= first) & (seconds < last)
    rows = list(zip(seconds[keep].tolist(), *(frame[k].to_numpy()[keep].tolist()
                                              for k in ("open", "high", "low", "close", "volume"))))
    out = data / "future" / market / "tick" / root
    out.mkdir(parents=True, exist_ok=True)
    month = contract_expiry(end).strftime("%Y%m")
    days, k = 0, 0
    while k < len(rows):
        day = rows[k][0] // 86400
        trades, quotes = [], []
        while k < len(rows) and rows[k][0] // 86400 == day:
            sec, o, h, lo, c, v = rows[k]
            ms, v = (sec - day * 86400) * 1000, int(v)
            quarter = v // 4
            path = (o, lo, h, c) if c >= o else (o, h, lo, c)
            for at, p, size in zip((ms, ms + 20000, ms + 40000, ms + 59999), path,
                                   (quarter, quarter, quarter, v - 3 * quarter)):
                s = price(p)
                trades.append(f"{at},{s},{size},,,0")
                quotes.append(f"{at},{s},100,{s},100,,0")
            k += 1
        name = (dt.date(1970, 1, 1) + dt.timedelta(days=int(day))).strftime("%Y%m%d")
        write_zip(out / f"{name}_trade.zip", f"{name}_{root}_tick_trade_{month}.csv", trades)
        write_zip(out / f"{name}_quote.zip", f"{name}_{root}_tick_quote_{month}.csv", quotes)
        days += 1
    print(f"future/{market}/{root}: tick files for {days} UTC days {start}..{end} from {symbol}, tick {tick}, "
          f"contract month {month}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(default_data()))
    ap.add_argument("--tickers", default="spy,qqq")
    ap.add_argument("--start", default="2025-12-01")
    ap.add_argument("--end", default="2026-11-30")
    ap.add_argument("--futures", default="")
    ap.add_argument("--bars", default=None)
    args = ap.parse_args()
    data = Path(args.data)
    if args.futures:
        for root in [t.strip().lower() for t in args.futures.split(",") if t.strip()]:
            write_future(data, args.bars, root, dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end))
        return
    first = dt.date.fromisoformat(args.start).strftime("%Y%m%d")
    last = dt.date.fromisoformat(args.end).strftime("%Y%m%d")
    for ticker in [t.strip().lower() for t in args.tickers.split(",") if t.strip()]:
        minute = data / "equity" / "usa" / "minute" / ticker
        if not minute.is_dir():
            raise SystemExit(f"{minute} is missing: run tools/BotCorpus/lean_bars.py first")
        out = data / "equity" / "usa" / "tick" / ticker
        out.mkdir(parents=True, exist_ok=True)
        days = 0
        for src in sorted(minute.glob("*_trade.zip")):
            day = src.name[:8]
            if not first <= day <= last:
                continue
            with zipfile.ZipFile(src) as z:
                rows = [r for r in z.read(z.namelist()[0]).decode("ascii").splitlines() if r.strip()]
            trades, quotes = ticks(rows)
            write_zip(out / f"{day}_trade.zip", f"{day}_{ticker}_Trade_Tick.csv", trades)
            write_zip(out / f"{day}_quote.zip", f"{day}_{ticker}_Quote_Tick.csv", quotes)
            days += 1
        print(f"equity/usa/{ticker}: tick files for {days} days {first}..{last}")


if __name__ == "__main__":
    main()
