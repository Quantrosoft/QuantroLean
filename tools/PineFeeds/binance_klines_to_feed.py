# MIT License
# Copyright (c) 2025 Quantrosoft Pte. Ltd.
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
"""Write a bars feed for the Pine run test (--bars or --feed) from Binance kline files.

Input: the monthly kline files of one symbol and interval in the layout Binance publishes them on its public data
site (data.binance.vision, spot/monthly/klines): CSV, optionally gzip-compressed, rows
'openTime,open,high,low,close,volume,closeTime,quoteVolume,trades,takerBuyBase,takerBuyQuote,ignore' with times in
milliseconds since 1970 UTC (microseconds, as in files from 2025 on, are accepted too), with or without a header line.

Output: '<out>' with 'time,open,high,low,close,Volume' (time = UNIX seconds UTC of the bar's open, the values as the
files have them, volume in the base asset) and '<out>.json' with the symbol (prefix, ticker, type crypto, currency and
base currency, time zone UTC, session hours 0000-0000 = around the clock, minimum tick, timeframe, source).

Checks, each a failure (exit code 2, no output): open times strictly increasing; every open time on the interval grid;
high >= max(open, close), low <= min(open, close), volume >= 0. Missing intervals (the exchange's maintenance stops)
are reported with their count and the longest gap and left as they are: no bar is invented.

    python binance_klines_to_feed.py --klines <dir> --prefix BINANCE --ticker BTCUSDT --base BTC --quote USDT
        --interval 60 --mintick 0.01 [--last N] --out <file.csv>

--interval is the bar length of the files in minutes; --out-interval M (a multiple of it) writes bars of M minutes
built from them on the UTC grid (open of the first, highest high, lowest low, close of the last, volume summed in
decimal arithmetic; a period without any file bar is missing as well, a period the files begin or end inside is
dropped); --last keeps the last N bars written.
"""
import argparse
import glob
import gzip
import hashlib
import json
import os
import sys
from decimal import Decimal


def read_rows(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="ascii") as f:
        for line in f:
            line = line.strip()
            if not line or not line[0].isdigit():
                continue
            yield line.split(",")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--klines", required=True)
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--ticker", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--quote", required=True)
    ap.add_argument("--interval", type=int, required=True)
    ap.add_argument("--mintick", type=float, required=True)
    ap.add_argument("--out-interval", type=int, default=0)
    ap.add_argument("--last", type=int, default=0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.klines, "*.csv")) + glob.glob(os.path.join(a.klines, "*.csv.gz")))
    if not files:
        print(f"[FEED] no kline files in {a.klines}")
        return 2
    step = a.interval * 60
    bars = []
    for path in files:
        for f in read_rows(path):
            t = int(f[0])
            t = t // 1_000_000 if t > 10**14 else t // 1000
            o, h, l, c, v = (float(x) for x in f[1:6])
            if bars and t <= bars[-1][0]:
                print(f"[FEED] {path}: open time {t} is not after the previous bar's {bars[-1][0]}")
                return 2
            if t % step != 0:
                print(f"[FEED] {path}: open time {t} is not on the {a.interval}-minute grid")
                return 2
            if h < max(o, c) or l > min(o, c) or v < 0:
                print(f"[FEED] {path}: bar {t} has high {h}, low {l}, open {o}, close {c}, volume {v}")
                return 2
            bars.append((t, f[1], f[2], f[3], f[4], f[5]))
    missing, longest = 0, 0
    for i in range(1, len(bars)):
        gap = (bars[i][0] - bars[i - 1][0]) // step - 1
        if gap > 0:
            missing += gap
            longest = max(longest, gap)
    out_interval = a.out_interval or a.interval
    if out_interval % a.interval != 0:
        print(f"[FEED] --out-interval {out_interval} is not a multiple of --interval {a.interval}")
        return 2
    if out_interval != a.interval:
        size = out_interval * 60
        built = []
        for t, o, h, l, c, v in bars:
            k = t - t % size
            h, l, v = Decimal(h), Decimal(l), Decimal(v)
            if built and built[-1][0] == k:
                b = built[-1]
                built[-1] = (k, b[1], max(b[2], h), min(b[3], l), c, b[5] + v)
            else:
                built.append((k, o, h, l, c, v))
        # A period the files begin or end inside is not whole: drop it rather than write a part of a bar.
        if built and bars[-1][0] + step < built[-1][0] + size:
            print(f"[FEED] dropped the last {out_interval}-minute bar {built[-1][0]}: the files end inside it")
            built.pop()
        if built and bars[0][0] > built[0][0]:
            print(f"[FEED] dropped the first {out_interval}-minute bar {built[0][0]}: the files begin inside it")
            built.pop(0)
        bars = [(t, o, str(h), str(l), c, str(v)) for t, o, h, l, c, v in built]
    if a.last > 0:
        bars = bars[-a.last:]
    with open(a.out, "w", encoding="ascii", newline="\n") as f:
        f.write("time,open,high,low,close,Volume\n")
        for b in bars:
            f.write(",".join(str(x) for x in b) + "\n")
    meta = {
        "prefix": a.prefix, "ticker": a.ticker, "type": "crypto", "currency": a.quote, "basecurrency": a.base,
        "description": f"{a.base} / {a.quote}", "timezone": "Etc/UTC", "session": "regular", "session_hours": "0000-0000",
        "mintick": a.mintick, "timeframe": str(out_interval),
        "source": f"Binance klines ({len(files)} monthly files)",
    }
    with open(a.out + ".json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, indent=2)
    with open(a.out, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    print(f"[FEED] {a.prefix}:{a.ticker} {out_interval}: {len(bars)} bars, first {bars[0][0]} last {bars[-1][0]} (UNIX s UTC), "
          f"{missing} missing intervals in the files (longest {longest}), {a.out} sha256 {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
