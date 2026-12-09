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
"""Convert the Pine logs of the 'Bar dump' indicator (bar_dump.pine) into a bars CSV.

The indicator writes every bar of the chart as 't,o,h,l,c,v;' records into log lines 'bars k <records>' of at most
~3800 characters and a last line 'bars-end chunks=N bars=M'. The Pine logs panel prefixes every line with its own
timestamp: '[2023-05-17T15:30:00.000+02:00]: bars 137 1677853800,381.249,...'. The panel is copied out as a text file
(one log line per text line); this script

  1. takes the last occurrence of every chunk k and the last 'bars-end' line (on a chart with a live bar the indicator
     logs its last chunk and the end line again on every update), requires chunks 1..N without a gap and N equal to
     the end line,
  2. joins the chunks, splits the records, requires M records with strictly increasing times and high >= max(open,
     close) >= min(open, close) >= low and volume >= 0 on every bar,
  3. writes <out.csv> with the header 'time,open,high,low,close,Volume' (time = UNIX seconds UTC of the bar's open, or
     with --iso the ISO-8601 form 'YYYY-MM-DDTHH:MM:SSZ'; prices as logged, up to 8 decimals) and prints bars, first
     and last bar (UTC) and the SHA-256 of both files,
  4. with the indicator's last 'symbol prefix=...|ticker=...|...' line (the chart's syminfo values and timeframe),
     writes them into the JSON sidecar <out.csv>.json with "source": "TradingView"; keys the line does not name
     (session_hours, aliases) are kept from an existing sidecar.

    python pinelogs_bars_to_csv.py [--iso] <pine_logs.txt> <out.csv>

Any check that fails stops the script with a message and exit code 2; nothing is written then."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str]) -> int:
    iso = "--iso" in argv
    args = [a for a in argv[1:] if a != "--iso"]
    if len(args) != 2:
        print(__doc__)
        return 2
    src, dst = Path(args[0]), Path(args[1])
    text = src.read_text(encoding="utf-8", errors="strict")

    chunks: dict[int, str] = {}
    for m in re.finditer(r"\]: bars (\d+) (\S+)", text):
        chunks[int(m.group(1))] = m.group(2)
    ends = re.findall(r"\]: bars-end chunks=(\d+) bars=(\d+)", text)
    if not ends:
        print("no 'bars-end' line found")
        return 2
    if len(ends) > 1:
        print(f"{len(ends)} 'bars-end' lines, taking the last one")
    n_chunks, n_bars = int(ends[-1][0]), int(ends[-1][1])
    missing = [k for k in range(1, n_chunks + 1) if k not in chunks]
    extra = [k for k in chunks if k > n_chunks or k < 1]
    if missing or extra:
        print(f"chunks: missing {missing[:20]} extra {extra[:20]} of {n_chunks}")
        return 2

    records = [r for r in "".join(chunks[k] for k in range(1, n_chunks + 1)).split(";") if r]
    if len(records) != n_bars:
        print(f"records: {len(records)} found, {n_bars} announced by the end line")
        return 2

    rows: list[tuple[int, str, str, str, str, str]] = []
    last_t = -1
    for i, r in enumerate(records):
        parts = r.split(",")
        if len(parts) != 6:
            print(f"record {i}: {len(parts)} fields in '{r[:80]}'")
            return 2
        t = int(parts[0])
        o, h, l, c = (float(x) for x in parts[1:5])
        if t <= last_t:
            print(f"record {i}: time {t} not after {last_t}")
            return 2
        if not (h >= max(o, c) and min(o, c) >= l):
            print(f"record {i} at {t}: high/low do not bracket open/close: {r}")
            return 2
        if not float(parts[5]) >= 0:
            print(f"record {i} at {t}: negative volume: {r}")
            return 2
        last_t = t
        rows.append((t, parts[1], parts[2], parts[3], parts[4], parts[5]))

    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write("time,open,high,low,close,Volume\n")
        for t, o, h, l, c, v in rows:
            stamp = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if iso else str(t)
            f.write(f"{stamp},{o},{h},{l},{c},{v}\n")

    first = datetime.fromtimestamp(rows[0][0], timezone.utc)
    last = datetime.fromtimestamp(rows[-1][0], timezone.utc)
    print(f"bars={len(rows)} chunks={n_chunks} first={first:%Y-%m-%d %H:%M}Z last={last:%Y-%m-%d %H:%M}Z")
    print(f"first record: {records[0]}")
    print(f"last record:  {records[-1]}")
    print(f"sha256 {src.name} {sha256(src)}")
    print(f"sha256 {dst.name} {sha256(dst)}")
    symbols = re.findall(r"\]: symbol (.+)", text)
    if symbols:
        fields = dict(pair.split("=", 1) for pair in symbols[-1].strip().split("|"))
        for key in ("mintick", "pointvalue", "mincontract"):
            if key in fields:
                fields[key] = float(fields[key])
        sidecar = dst.with_name(dst.name + ".json")
        meta = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
        meta.update(fields)
        meta["source"] = "TradingView"
        tmp = sidecar.with_name(sidecar.name + ".tmp")
        tmp.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        tmp.replace(sidecar)
        print(f"symbol: {symbols[-1].strip()}")
        print(f"sha256 {sidecar.name} {sha256(sidecar)}")
    else:
        print("no 'symbol' line (an older bar_dump.pine): no sidecar written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
