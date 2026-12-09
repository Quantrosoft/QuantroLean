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
"""Compare the run test's trade lists with TradingView's on the pineforge validation corpus.

The pineforge corpus (github.com/pineforge-4pass/pineforge-corpus, Apache-2.0) holds 312 Pine v6 strategies, each with
the trade list TradingView exported for it (`tv_trades.csv`) on BINANCE:ETHUSDT.P, 15-minute chart, and the
Binance ETH-USDT-USDT perpetual 1-minute bars the chart is built from (`data/ohlcv_ETH-USDT-USDT_1m.csv`). The corpus
stays outside this repository and is passed by path.

    pineforge_parity.py prepare <corpus> <work>
        writes the 15-minute chart (900-second buckets of the 1-minute bars: first open, highest high, lowest low,
        last close, summed volume) as run-test bars with their symbol (<csv>.json), the copies the probes start from
        (series_starts: a probe's `inputs.json` `ohlcv_start_ms` when it is a capture start, else each of the corpus's
        capture starts that lies before TradingView's first entry, or the whole feed where none does, and the UTC
        midnight of that entry's day), the 1-minute feed for the probes that read a lower
        timeframe or declare the bar magnifier (its 2-minute bars are built from it), one folder of probes per chart and start (<work>/probes/<key>/<probe>/strategy.pine) and
        <work>/runs.txt, one run-test argument list per folder (--bars, --trades <work>/trades/<key>, --feed,
        --bar-magnifier-bars for a folder with a magnified probe, the folder).
    pineforge_parity.py compare <corpus> <work> [--details N]
        reads <work>/trades/<key>/<probe>__strategy.csv (the run test's --trades) and every probe's TradingView list,
        takes per probe the start under which the run has the fewest trades before TradingView's first entry (the
        earliest on a tie), and prints one line per probe with that start and a summary.

Matching: TradingView's times are the chart's wall clock (the probe's `tv_trades_csv_tz`, else UTC+8, as the corpus
documents); the window is TradingView's first entry to its last time, trades of ours outside it are counted apart.
A trade pairs with TradingView's when the direction is the same and entry and exit times are within one hour and the
entry prices within 3 USDT. A probe is `exact` when every trade pairs, with the same entry and exit time, entry and exit
price within 1e-9 and size within 1e-9, `close` when the counts are equal, every TradingView trade pairs and the 90th
percentiles of the relative differences are at most 0.01 % (entry and exit price) and 1 % (net profit, trades with a
TradingView profit above 0.01), else `differs`. Probes whose TradingView list was taken with inputs or strategy
properties other than the script's defaults, or with a bar magnifier setting other than the script's declaration,
are `skipped` (the run test runs the script's declaration).
"""
import bisect
import csv
import decimal
import json
import re
import shutil
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SYMBOL = {
    "prefix": "BINANCE",
    "ticker": "ETHUSDT.P",
    "type": "crypto",
    "currency": "USDT",
    "basecurrency": "ETH",
    "description": "ETH / TetherUS PERPETUAL CONTRACT",
    "timezone": "Etc/UTC",
    "session": "regular",
    "session_hours": "0000-0000",
    "mintick": 0.01,
    "pointvalue": 1,
    # TradingView's lot for BINANCE:ETHUSDT.P: the corpus's TradingView captures name it (runtime_overrides
    # syminfo_metadata mincontract 0.0001 in 26 probes) and every size in the exported trade lists has 4 decimals.
    "mincontract": 0.0001,
}
ZONES = {"asia_taipei": 8, "utc_plus_8": 8, "utc": 0}


def probes(corpus):
    for d in sorted((corpus / "validation").iterdir()):
        if (d / "strategy.pine").exists():
            meta = json.loads((d / "inputs.json").read_text(encoding="utf-8")) if (d / "inputs.json").exists() else {}
            yield d, meta


# The series starts of the corpus's TradingView captures that the probes name (inputs.json ohlcv_start_ms):
# 2025-03-31 00:00 UTC (38 probes) and 2025-04-05 00:00 UTC (7 probes).
CAPTURE_STARTS = (1743379200000, 1743811200000)


def tv_first_entry_ms(d, meta):
    tv_csv = d / meta.get("tv_trades_csv", "tv_trades.csv")
    if not tv_csv.exists():
        return None
    tv = tv_trades(tv_csv, ZONES[meta.get("tv_trades_csv_tz", "utc_plus_8")])
    entries = [t["entry_time"] for t in tv if "entry_time" in t]
    return int(min(entries).timestamp() * 1000) if entries else None


def series_starts(d, meta):
    """The first bars TradingView may have run the probe on (UNIX ms; None = the whole feed): the probe's own
    ohlcv_start_ms when it is a capture start, else every capture start before TradingView's first entry, or the whole
    feed where none is, and the UTC midnight of that entry's day (with the probe's own ohlcv_start_ms, if it names
    another one). Of several the comparison takes the one under which the run has the fewest trades before
    TradingView's first entry (TradingView did not run on bars where the script trades and it shows no trade), the
    earliest on a tie (the whole feed first).

    The capture starts the corpus names are UTC midnights; the probe ta-stochastic-rsi-cross-01 names none and its
    list begins with a trade the whole feed does not make (the indicators of a series begun years earlier have settled):
    from the UTC midnight of its first entry's day, 2025-02-04, the run makes that trade and every one after it.

    An ohlcv_start_ms that is no capture start is pineforge's fit of its own engine, not a capture: the probe
    ta-momentum-roc-zero-cross-01 names 2025-04-05 00:15 UTC, a start that reproduces TradingView's list only with
    pineforge's ta.crossunder firing on a bar whose previous value is na; with the capture start 00:00 and
    ta.crossunder as the reference defines it (the previous value greater or equal) the run reproduces the list."""
    first = tv_first_entry_ms(d, meta)
    if first is None:
        return [meta["ohlcv_start_ms"]] if meta.get("ohlcv_start_ms") else [None]
    captures = [s for s in CAPTURE_STARTS if s <= first]
    starts = sorted(set(captures) | {first - first % 86_400_000})
    own = meta.get("ohlcv_start_ms")
    if own:
        return [own] if own in CAPTURE_STARTS else sorted(set(starts + [own]))
    return starts if captures else [None] + starts


def magnified(d):
    """True when the script declares the bar magnifier (strategy(use_bar_magnifier=true))."""
    return re.search(r"use_bar_magnifier\s*=\s*true", (d / "strategy.pine").read_text(encoding="utf-8")) is not None


def skip_reason(d, meta):
    """Why a probe cannot be compared with a run of the script's defaults on chart bars, or None."""
    overrides = meta.get("runtime_overrides", {})
    if "bar_magnifier" in overrides and bool(overrides["bar_magnifier"]) != magnified(d):
        return "bar magnifier set apart from the script's declaration"
    if meta.get("strategy_overrides"):
        return "strategy properties overridden"
    known = {"tv_trades_csv_tz", "script_tf", "ohlcv_csv", "input_tf", "ohlcv_start_ms", "runtime_overrides",
             "validation_overrides", "tv_trades_csv", "expected_tier", "engine_chart_timezone", "chart_timezone",
             "notes", "parity_profile"}
    inputs = [k for k in meta if not k.startswith("_") and k not in known]
    if inputs:
        return "inputs overridden: " + ", ".join(inputs)
    return None


def read_minutes(path):
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        header = next(r)
        assert header[:6] == ["timestamp", "open", "high", "low", "close", "volume"], header
        for row in r:
            yield int(row[0]), row[1], row[2], row[3], row[4], row[5]


def write_bars(path, rows, timeframe, source):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write("time,open,high,low,close,Volume\n")
        for t, o, h, l, c, v in rows:
            f.write(f"{t // 1000},{o},{h},{l},{c},{v}\n")
    tmp.replace(path)
    meta = dict(SYMBOL, timeframe=timeframe, source=source)
    path.with_name(path.name + ".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def resample(minutes, seconds):
    bucket = None
    for t, o, h, l, c, v in minutes:
        b = t - t % (seconds * 1000)
        if bucket is not None and b != bucket[0]:
            yield bucket[0], bucket[1], bucket[2][1], bucket[3][1], bucket[4], str(bucket[5])
            bucket = None
        if bucket is None:
            bucket = [b, o, (float(h), h), (float(l), l), c, decimal.Decimal(v)]
        else:
            if float(h) > bucket[2][0]:
                bucket[2] = (float(h), h)
            if float(l) < bucket[3][0]:
                bucket[3] = (float(l), l)
            bucket[4] = c
            bucket[5] += decimal.Decimal(v)
    if bucket is not None:
        yield bucket[0], bucket[1], bucket[2][1], bucket[3][1], bucket[4], str(bucket[5])


def prepare(corpus, work):
    minutes_csv = corpus / "data" / "ohlcv_ETH-USDT-USDT_1m.csv"
    feeds = work / "feeds"
    feeds.mkdir(parents=True, exist_ok=True)
    source = "Binance ETH-USDT-USDT perpetual 1m (pineforge corpus data)"
    chart = list(resample(read_minutes(minutes_csv), 900))
    write_bars(feeds / "ETHUSDT_15.csv", chart, "15", source + ", 15m buckets")
    print(f"[PARITY] 15m chart: {len(chart)} bars")
    groups = {}
    for d, meta in probes(corpus):
        lower = (meta.get("input_tf") == "1" or "ohlcv_ETH-USDT-USDT_1m" in meta.get("ohlcv_csv", "")
                 or magnified(d))
        for start in series_starts(d, meta):
            key = ("from" + str(start) if start else "full") + ("_1m" if lower else "")
            groups.setdefault(key, []).append(d)
    if any(k.endswith("_1m") for k in groups):
        write_bars(feeds / "ETHUSDT_1.csv", list(read_minutes(minutes_csv)), "1", source)
    runs = []
    for key, dirs in sorted(groups.items()):
        bars = feeds / "ETHUSDT_15.csv"
        if key.startswith("from"):
            start = int(key[4:].split("_")[0])
            bars = feeds / f"ETHUSDT_15_from{start}.csv"
            write_bars(bars, [b for b in chart if b[0] >= start], "15", source + f", 15m buckets from {start}")
        folder = work / "probes" / key
        if folder.exists():
            shutil.rmtree(folder)
        for d in dirs:
            (folder / d.name).mkdir(parents=True)
            shutil.copy2(d / "strategy.pine", folder / d.name / "strategy.pine")
        args = ["--bars", str(bars), "--trades", str(work / "trades" / key)]
        if key.endswith("_1m"):
            args += ["--feed", str(feeds / "ETHUSDT_1.csv")]
        # The whole chart magnified, also its first day before the bars TradingView's lists prove magnified: the
        # comparison shows whether TradingView magnified them too (PineBarMagnifier.MeasuredBars).
        if any(magnified(d) for d in dirs):
            args += ["--bar-magnifier-bars", "1000000"]
        runs.append(" ".join(args + [str(folder)]))
        print(f"[PARITY] {key}: {len(dirs)} probes")
    (work / "runs.txt").write_text("\n".join(runs) + "\n", encoding="utf-8", newline="\n")


def tv_trades(path, hours):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    head = rows[0]

    def col(prefix):
        return next(i for i, h in enumerate(head) if h.startswith(prefix))

    i_n, i_type, i_time, i_signal = col("Trade"), col("Type"), col("Date"), col("Signal")
    i_price, i_qty, i_pnl = col("Price"), col("Size (qty)") if any(h.startswith("Size (qty)") for h in head) else col("Size"), col("Net PnL")
    trades = {}
    for r in rows[1:]:
        if not r:
            continue
        t = trades.setdefault(int(r[i_n]), {})
        when = datetime.strptime(r[i_time], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) - timedelta(hours=hours)
        kind = r[i_type].split()
        t["long"] = kind[1] == "long"
        if kind[0] == "Entry":
            t["entry_time"], t["entry_price"] = when, float(r[i_price])
            t["size"] = float(r[i_qty])
        else:
            t["exit_time"], t["exit_price"] = when, float(r[i_price])
            t["profit"] = float(r[i_pnl])
            t["open"] = r[i_signal] == ""
    return [trades[k] for k in sorted(trades)]


def our_trades(path):
    out = []
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            def iso(s):
                return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if s else None
            out.append({
                "long": r["type"] == "long", "entry_time": iso(r["entry_time"]), "entry_price": float(r["entry_price"]),
                "exit_time": iso(r["exit_time"]), "exit_price": float(r["exit_price"]) if r["exit_price"] else None,
                "size": float(r["size"]), "profit": float(r["profit"]) if r["profit"] else None, "open": not r["exit_time"],
            })
    return out


def grade(tv, ours, trail):
    hour = timedelta(hours=1)
    first = min(t["entry_time"] for t in tv)
    # TradingView lists a trade still open at its last bar with that bar's time as the exit time: its data end. Without
    # an open trade the data end is unknown, the last time of the list stands for it.
    end = max(max(t["entry_time"], t.get("exit_time", t["entry_time"])) for t in tv)
    before = [t for t in ours if t["entry_time"] < first - hour]
    after = [t for t in ours if t["entry_time"] > end]
    mine = sorted((dict(t) for t in ours if first - hour <= t["entry_time"] <= end), key=lambda t: t["entry_time"])
    for t in mine:
        if not t["open"] and t["exit_time"] > end:
            t["open"] = True
    starts = [t["entry_time"] for t in mine]
    used = set()
    pairs = []
    for t in tv:
        for j in range(bisect.bisect_left(starts, t["entry_time"] - hour), bisect.bisect_right(starts, t["entry_time"] + hour)):
            o = mine[j]
            if j in used or o["long"] != t["long"]:
                continue
            if abs(o["entry_price"] - t["entry_price"]) > 3:
                continue
            if not t.get("open") and not o["open"] and abs(o["exit_time"] - t["exit_time"]) > hour:
                continue
            used.add(j)
            pairs.append((t, o))
            break
    exact = len(pairs) == len(tv) == len(mine) and all(
        t["entry_time"] == o["entry_time"] and abs(t["entry_price"] - o["entry_price"]) <= 1e-9
        and abs(t["size"] - o["size"]) <= 1e-9
        and (t.get("open") and o["open"] or not t.get("open") and not o["open"] and t["exit_time"] == o["exit_time"]
             and abs(t["exit_price"] - o["exit_price"]) <= 1e-9)
        for t, o in pairs)

    def p90(xs):
        return statistics.quantiles(xs, n=10)[-1] if len(xs) >= 2 else (xs[0] if xs else 0.0)

    closed = [(t, o) for t, o in pairs if not t.get("open") and not o["open"]]
    entry = p90([abs(o["entry_price"] - t["entry_price"]) / t["entry_price"] for t, o in pairs])
    exit_ = p90([abs(o["exit_price"] - t["exit_price"]) / t["exit_price"] for t, o in closed])
    pnl = p90([abs(o["profit"] - t["profit"]) / abs(t["profit"]) for t, o in closed if abs(t["profit"]) > 0.01])
    close = (len(mine) == len(tv) and len(pairs) == len(tv) and entry <= 1e-4 and exit_ <= (5e-4 if trail else 1e-4)
             and pnl <= (1.0 if trail else 0.01))
    tier = "exact" if exact else "close" if close else "differs"
    paired_tv = {id(t) for t, _ in pairs}
    first_miss = next((t for t in tv if id(t) not in paired_tv), None)
    first_extra = next((o for j, o in enumerate(mine) if j not in used), None)
    first_diff = next(((t, o) for t, o in closed if abs(t["exit_price"] - o["exit_price"]) > 1e-9
                       or t["exit_time"] != o["exit_time"] or abs(t["size"] - o["size"]) > 1e-9), None)
    return {"tier": tier, "tv": len(tv), "ours": len(mine), "paired": len(pairs), "before": len(before),
            "after": len(after), "entry_p90": entry, "exit_p90": exit_, "pnl_p90": pnl, "first_miss": first_miss,
            "first_extra": first_extra, "first_diff": first_diff}


def compare(corpus, work, details):
    counts = {}
    lines = []
    for d, meta in probes(corpus):
        reason = skip_reason(d, meta)
        name = d.name
        candidates = sorted(work.glob(f"trades/*/{name}__strategy.csv"))
        tv_csv = d / meta.get("tv_trades_csv", "tv_trades.csv")
        if reason:
            tier, text = "skipped", reason
        elif not tv_csv.exists():
            tier, text = "skipped", "no TradingView list"
        elif not candidates:
            tier, text = "no run", "the run test wrote no trade list (see its log)"
        else:
            zone = meta.get("tv_trades_csv_tz", "utc_plus_8")
            tv = tv_trades(tv_csv, ZONES[zone])
            if not tv:
                tier, text = "skipped", "TradingView list is empty"
            else:
                trail = "trail_" in (d / "strategy.pine").read_text(encoding="utf-8")
                # Of several series starts the one with the fewest of our trades before TradingView's first entry,
                # the earliest on a tie (series_starts).
                graded = [(grade(tv, our_trades(p), trail), p.parent.name) for p in candidates]
                g, key = min(graded, key=lambda x: (x[0]["before"], "" if x[1].startswith("full") else x[1]))
                start = (datetime.fromtimestamp(int(key[4:].split("_")[0]) / 1000, timezone.utc).strftime("%Y-%m-%d %H:%MZ")
                         if key.startswith("from") else "whole feed")
                tier = g["tier"]
                text = (f"tv={g['tv']} ours={g['ours']} paired={g['paired']} before={g['before']} after={g['after']} "
                        f"entry_p90={g['entry_p90']:.2e} exit_p90={g['exit_p90']:.2e} pnl_p90={g['pnl_p90']:.2e} "
                        f"start={start}")
                if details:
                    def show(t):
                        s = f"{'long' if t['long'] else 'short'} {t['entry_time']:%Y-%m-%d %H:%M}Z {t['entry_price']} x{t['size']:g}"
                        return s + (" open" if t["open"] else f" -> {t['exit_time']:%Y-%m-%d %H:%M}Z {t['exit_price']}")
                    if g["first_miss"] is not None:
                        text += " | first unpaired TV: " + show(dict(g["first_miss"], open=g["first_miss"].get("open", False)))
                    if g["first_extra"] is not None:
                        text += " | first unpaired ours: " + show(g["first_extra"])
                    if g["first_diff"] is not None:
                        t, o = g["first_diff"]
                        text += " | first differing exit: TV " + show(dict(t, open=False)) + " / ours " + show(o)
        counts[tier] = counts.get(tier, 0) + 1
        lines.append(f"{tier:8} {name}: {text}")
    for line in lines:
        print(line)
    print("[PARITY][END] " + " ".join(f"{k}={v}" for k, v in sorted(counts.items())))


def main(argv):
    if len(argv) < 3 or argv[0] not in ("prepare", "compare"):
        print(__doc__)
        return 2
    corpus, work = Path(argv[1]), Path(argv[2])
    if argv[0] == "prepare":
        prepare(corpus, work)
    else:
        compare(corpus, work, "--details" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
