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
"""Worker: one strategy written in thinkScript, run on the bars of the shims (thinkscript.py reads it and says what is reckoned how).

  python -B run_thinkscript.py --file X.txt --run-dir out [--bars <folder>] [--markets NAS100,XAUUSD] [--timeframes 15m,1h,4h,1d]
      [--volume-bars <folder>] [--set name=value] [--max-bars 200000] [--trades] [--equity] [--time-limit 240]

A strategy knows neither its market nor the size of its bars: every pair of --markets and --timeframes is one run. A run whose bars are
larger than a period the strategy asks for is refused, as on the platform, and says so.

[VOLUME-BARS] a strategy whose orders hang on volume runs on the markets of --volume-bars when that folder is given: the volume of a
contract for difference counts price changes, not contracts.
[OTHER-FUTURE] --other-future <seconds>: the prices from there on are other ones; a strategy that knows no future orders the same before.

The day of a currency ends at 17:00 New York, that of an index or a metal at 18:00, that of a coin at midnight UTC. Bid, ask and last are
one price; costs are not part of the result (fee 0). Every trade_list row is scaled so that the middle fill is worth the deposit: entry,
exit, units, entry price, exit price, gross, market, side, fee, number."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

SHIM_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SHIM_ROOT.parent))
from quantrolean_shims import run_motivewave, thinkscript  # noqa: E402
from quantrolean_shims.bars import BASE_TF_S, COINS, BarSource, default_folder, market_name, tf_seconds  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.runner_common import flush_equity  # noqa: E402


def day_end(market: str):
    """the hour in New York at which a market's day ends; None: midnight UTC"""
    return None if market in COINS else 18 if market[:3] in ("XAU", "XAG") or not (len(market) == 6 and market.isalpha()) else 17


def rows(bars, market, tf, most):
    d = bars.frame(market, tf)
    d = d.iloc[-most:] if most else d
    t = d["date"].dt.tz_localize(None).to_numpy("datetime64[s]").astype(np.int64)
    return t, {k: d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume")}


def one(program, bars, market, tf, args, sizes) -> dict:
    t, px = rows(bars, market, tf, args.max_bars)

    def other(name):
        m = market_name(name, bars.available)
        return rows(bars, m, tf, args.max_bars) if m else None
    tick = float(bars.describe(market).get("tick") or 10.0 ** (np.floor(np.log10(np.median(px["close"]))) - 4))
    chart = thinkscript.Chart(t, *(px[k] for k in ("open", "high", "low", "close", "volume")), tf_seconds(tf), market, tick, day_end(market), other)
    run = thinkscript.Run(program, chart)
    b = run.trade()
    said = {"market": market, "bars": len(t), "fills": b.fills, "signals": b.signals, "until": int(t[-1]) * 1000}
    r = run_motivewave.result(said, args.file.stem[:12], tf, t * 1000, px["close"], args)
    ahead = [k for k, s in enumerate(run.specs) if s["ahead"]]
    r |= {k: v for k, v in (("one_unit", b.sizeless), ("unsized", b.unsized), ("orders_that_read_ahead", ahead), ("resting", [k for k, s in enumerate(run.specs) if s["rests"]])) if v}
    if b.better:
        r["asked_bp"] = round(float(np.mean(b.better)), 2)
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", required=True, type=lambda x: Path(os.path.abspath(x)))
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--volume-bars", default=None)
    ap.add_argument("--markets", default="NAS100,US500,XAUUSD,EURUSD,BTCUSD")
    ap.add_argument("--timeframes", default="15m,1h,4h,1d")
    ap.add_argument("--max-bars", type=int, default=200000, help="bars of each run")
    ap.add_argument("--time-limit", type=float, default=240.0, help="seconds after which no further run begins")
    ap.add_argument("--set", action="append", default=[], help="an input of the strategy: name=value")
    ap.add_argument("--other-future", type=int, default=None)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    args = ap.parse_args()
    run_dir, t0, begin = Path(os.path.abspath(args.run_dir)), time.time(), spent()
    run_dir.mkdir(parents=True, exist_ok=True)
    out = {"file": str(args.file), "status": "error"}
    BarSource.other_future = args.other_future
    sets = dict(s.partition("=")[::2] for s in args.set)
    try:
        text = args.file.read_text(encoding="utf-8", errors="replace")
        program = thinkscript.Program(text, sets)
        out |= {k: v for k, v in (("skipped", program.skipped[:20]), ("slips", program.slips[:20])) if v}
        if not program.orders:
            out["status"] = "no_strategy"
            out["error"] = {"type": "no_order", "msg": "it orders nothing"}
        else:
            bars, markets, results, late = BarSource(Path(args.bars), args.markets.split(",")[0]), args.markets.split(","), [], []
            if args.volume_bars and thinkscript.reads(program):
                bars = BarSource(Path(args.volume_bars), markets[0])
                markets = [m for m in markets if m in bars.available]
                out["volume_bars"] = True
            for m in markets:
                for tf in args.timeframes.split(","):
                    if spent() - begin > args.time_limit:
                        late.append(f"{m} {tf}")
                        continue
                    if not any((bars.folder / f"{m}_{x}.npz").exists() for x in BASE_TF_S if tf_seconds(tf) % BASE_TF_S[x] == 0):
                        continue
                    try:
                        results.append(one(thinkscript.Program(text, sets), bars, m, tf, args, None))
                    except thinkscript.Refused as e:
                        results.append({"class": args.file.stem[:12], "status": "refused", "symbol": m, "timeframe": tf, "trades": 0, "error": {"type": "refused", "msg": f"it asks for {e}"}})
            if late:
                out["not_run"] = late
            ran = [r for r in results if r["status"] == "ok"]
            out["status"] = "ok" if ran else "refused" if results else "error"
            if results:
                out["results"] = results
            if not ran:
                out["error"] = results[0]["error"] if results else {"type": "time", "msg": "no run in time"}
    except thinkscript.Refused as e:
        out["status"], out["error"] = "refused", {"type": "refused", "msg": f"it asks for {e}"}
    except Exception as e:
        out["error"] = {"type": type(e).__name__, "msg": str(e)[:600]}
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(str(run_dir), out.get("results"))
    (run_dir / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
