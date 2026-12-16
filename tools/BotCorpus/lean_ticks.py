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

<data> is the folder tools/BotCorpus/lean_bars.py writes (default %LOCALAPPDATA%/Quantrosoft/BotCorpus/lean_data).
For each equity ticker and day of its minute files in [start, end] it writes equity/usa/tick/<ticker>/<day>_trade.zip
and <day>_quote.zip in Lean's tick format: each minute bar becomes four trade ticks - open at the bar's first
millisecond, then low and high (an up bar: close >= open) or high and low (a down bar) at +20 s and +40 s, close at
the bar's last millisecond - so that the minute bars a NinjaScript strategy builds from them are the corpus bars
again (open, high, low, close; the volume split over the four ticks, the remainder on the close). Each trade tick
comes with a quote tick of the same time whose bid and ask are the trade price (the corpus minute bars are trade
bars: no spread). This is the bar path NinjaTrader's own backtest on minute bars assumes as well; what happens
inside a minute beyond it is not known from the data.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import os
import zipfile
from pathlib import Path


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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(default_data()))
    ap.add_argument("--tickers", default="spy,qqq")
    ap.add_argument("--start", default="2025-12-01")
    ap.add_argument("--end", default="2026-11-30")
    args = ap.parse_args()
    data = Path(args.data)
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
